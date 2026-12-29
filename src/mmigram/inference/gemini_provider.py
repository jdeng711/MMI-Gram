"""
Self-contained Gemini Provider & Telemetry Client for MMI-Gram.

Retry ownership invariant:
  - ``generate_content_with_telemetry`` executes a SINGLE bounded API request and records
    every attempt (both successes and failures) in ``_session_telemetry["invocations"]``.
  - Retry loops and per-attempt budget reservations are owned exclusively by ``BatchRunner``,
    eliminating hidden inner retry loops that obscure real attempt counts and spend.

Scientific integrity guarantees:
  - Never silently switches providers or models on error or rate limit.
  - Defaults to Google AI Studio (local bytes, zero GCS upload) with optional Vertex AI.
  - Enforces bounded request configuration (HTTP timeout and ``max_output_tokens``).
  - Lazy-imports ``google.genai`` so offline usage requires zero cloud SDKs.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from ..workflow.batch_runner import GEMINI_38_FLASH_PRICING, calculate_cost_usd

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

SUPPORTED_PROVIDERS = ("ai_studio", "vertex_ai")
DEFAULT_PROVIDER = "ai_studio"
DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_THINKING_LEVEL = "HIGH"
# Shared budget across thoughts + structured JSON output on Gemini 3.x HIGH thinking;
# 16384 prevents ambiguous pages from exhausting max_output_tokens during thinking before emitting JSON.
DEFAULT_MAX_OUTPUT_TOKENS = 32768
DEFAULT_TIMEOUT_SECONDS = 120.0
SUPPORTED_THINKING_LEVELS_38 = frozenset({"HIGH", "MEDIUM", "LOW"})

_cached_client: Any = None
_cached_provider: Optional[str] = None
_last_telemetry: Optional[Dict[str, Any]] = None
_session_telemetry: Dict[str, Any] = {
    "calls": 0,
    "failed_calls": 0,
    "prompt_tokens": 0,
    "candidates_tokens": 0,
    "thoughts_tokens": 0,
    "cached_tokens": 0,
    "total_tokens": 0,
    "estimated_cost_usd": 0.0,
    "invocations": [],
}


def _import_genai():
    try:
        from google import genai
        from google.genai import types

        return genai, types
    except ImportError as exc:
        raise ImportError(
            "Live Gemini inference requires 'google-genai'. Install with: pip install -e '.[live]'"
        ) from exc


def get_active_provider() -> str:
    global _cached_provider
    if _cached_provider:
        return _cached_provider
    raw = os.environ.get("GEMINI_PROVIDER", DEFAULT_PROVIDER).strip().lower()
    if raw not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"Unsupported Gemini provider '{raw}'. Supported providers: {list(SUPPORTED_PROVIDERS)}"
        )
    _cached_provider = raw
    return _cached_provider


def set_active_provider(provider: str) -> None:
    global _cached_client, _cached_provider
    clean = provider.strip().lower()
    if clean not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"Invalid Gemini provider '{provider}'. Must be one of: {list(SUPPORTED_PROVIDERS)}"
        )
    _cached_provider = clean
    os.environ["GEMINI_PROVIDER"] = clean
    _cached_client = None


def get_gemini_api_key() -> Optional[str]:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if key:
        return key.strip().strip('"').strip("'")
    return None


def validate_provider_configuration(provider: Optional[str] = None) -> Tuple[bool, List[str]]:
    """Verify credentials and configuration for the requested Gemini provider."""
    target = (provider or get_active_provider()).strip().lower()
    missing: List[str] = []

    if target == "ai_studio":
        if not get_gemini_api_key():
            missing.append(
                "GEMINI_API_KEY or GOOGLE_API_KEY is not set in environment or .env file."
            )
    elif target == "vertex_ai":
        project_id = os.environ.get("GCS_PROJECT_ID") or os.environ.get("projectID")
        if not project_id:
            missing.append("Environment variable GCS_PROJECT_ID or projectID not set for Vertex AI.")
        creds_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
        creds_json = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS_JSON")
        if not creds_path and not creds_json:
            missing.append("GOOGLE_APPLICATION_CREDENTIALS not set for Vertex AI authentication.")
        elif creds_path and not Path(creds_path).exists():
            missing.append(f"Vertex AI credentials file not found: {creds_path}")
    else:
        missing.append(f"Unrecognized provider '{target}'. Choose from {list(SUPPORTED_PROVIDERS)}")

    return (len(missing) == 0, missing)


def create_genai_client(
    provider: Optional[str] = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> Any:
    genai, _ = _import_genai()
    target = (provider or get_active_provider()).strip().lower()
    is_valid, issues = validate_provider_configuration(target)
    if not is_valid:
        raise ValueError(
            f"Cannot initialize Gemini provider '{target}':\n  - " + "\n  - ".join(issues)
        )
    if timeout_seconds <= 0:
        raise ValueError(f"timeout_seconds must be > 0, got {timeout_seconds}")

    if target == "ai_studio":
        return genai.Client(
            api_key=get_gemini_api_key(),
            http_options={"timeout": int(timeout_seconds * 1000)},
        )
    if target == "vertex_ai":
        project_id = os.environ.get("GCS_PROJECT_ID") or os.environ.get("projectID")
        location = os.environ.get("GCS_REGION", "us-central1")
        return genai.Client(
            vertexai=True,
            project=project_id,
            location=location,
            http_options={"timeout": int(timeout_seconds * 1000)},
        )
    raise ValueError(f"Unsupported provider '{target}'")


def get_genai_client() -> Any:
    global _cached_client
    if _cached_client is None:
        _cached_client = create_genai_client()
    return _cached_client


def set_genai_client(client: Any) -> None:
    global _cached_client
    _cached_client = client


def detect_mime_type(file_path: Union[str, Path]) -> str:
    ext = Path(file_path).suffix.lower()
    mime_map = {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
        ".webm": "video/webm",
        ".txt": "text/plain",
        ".json": "application/json",
    }
    return mime_map.get(ext, "application/octet-stream")


def load_local_media_part(file_path: Union[str, Path], mime_type: Optional[str] = None) -> Any:
    """Read local file bytes directly into google.genai types.Part.from_bytes."""
    _, types = _import_genai()
    p = Path(file_path).resolve()
    if not p.exists():
        raise FileNotFoundError(f"Media file not found at: {p}")
    raw_bytes = p.read_bytes()
    if not raw_bytes:
        raise ValueError(f"Media file at {p} is empty (0 bytes)")
    return types.Part.from_bytes(data=raw_bytes, mime_type=mime_type or detect_mime_type(p))


def get_safety_settings() -> List[Any]:
    _, types = _import_genai()
    return [
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
            threshold=types.HarmBlockThreshold.BLOCK_NONE,
        ),
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
            threshold=types.HarmBlockThreshold.BLOCK_NONE,
        ),
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
            threshold=types.HarmBlockThreshold.BLOCK_NONE,
        ),
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
            threshold=types.HarmBlockThreshold.BLOCK_NONE,
        ),
    ]


def build_generation_config(
    model_name: str = DEFAULT_MODEL,
    json_mode: bool = True,
    thinking_level: Optional[str] = None,
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    response_json_schema: Optional[Dict[str, Any]] = None,
) -> Any:
    """
    Build a bounded GenerateContentConfig tailored to the requested model.
    Enforces ``max_output_tokens > 0``, validates Gemini 3.x thinking levels, and
    attaches ``response_json_schema`` when structured JSON decoding is requested.
    """
    if max_output_tokens <= 0:
        raise ValueError(f"max_output_tokens must be > 0, got {max_output_tokens}")

    _, types = _import_genai()
    sf_settings = get_safety_settings()
    is_gemini_3 = "3.8" in model_name.lower() or "gemini-3" in model_name.lower()

    extra_schema_kwargs: Dict[str, Any] = {}
    if json_mode and response_json_schema is not None:
        extra_schema_kwargs["response_json_schema"] = response_json_schema

    if is_gemini_3:
        t_level_str = (thinking_level or os.environ.get("GEMINI_THINKING_LEVEL", DEFAULT_THINKING_LEVEL)).upper()
        if t_level_str not in SUPPORTED_THINKING_LEVELS_38:
            raise ValueError(
                f"Unsupported thinking level '{t_level_str}' for {model_name}. "
                f"Supported levels: {sorted(SUPPORTED_THINKING_LEVELS_38)}."
            )
        level_enum = getattr(types.ThinkingLevel, t_level_str, types.ThinkingLevel.HIGH)
        thinking_cfg = types.ThinkingConfig(
            thinking_level=level_enum,
            include_thoughts=True,
        )
        return types.GenerateContentConfig(
            thinking_config=thinking_cfg,
            safety_settings=sf_settings,
            max_output_tokens=int(max_output_tokens),
            response_mime_type="application/json" if json_mode else None,
            **extra_schema_kwargs,
        )

    return types.GenerateContentConfig(
        temperature=0.4,
        top_p=0.95,
        top_k=20,
        candidate_count=1,
        max_output_tokens=int(max_output_tokens),
        safety_settings=sf_settings,
        response_mime_type="application/json" if json_mode else None,
        **extra_schema_kwargs,
    )


def get_last_telemetry() -> Optional[Dict[str, Any]]:
    return dict(_last_telemetry) if _last_telemetry is not None else None


def get_session_telemetry() -> Dict[str, Any]:
    return {
        **{k: v for k, v in _session_telemetry.items() if k != "invocations"},
        "invocations": list(_session_telemetry["invocations"]),
    }


def reset_session_telemetry() -> None:
    global _last_telemetry, _session_telemetry
    _last_telemetry = None
    _session_telemetry = {
        "calls": 0,
        "failed_calls": 0,
        "prompt_tokens": 0,
        "candidates_tokens": 0,
        "thoughts_tokens": 0,
        "cached_tokens": 0,
        "total_tokens": 0,
        "estimated_cost_usd": 0.0,
        "invocations": [],
    }


def _extract_usage_counts(obj: Any) -> Tuple[int, int, int, int, int]:
    usage = getattr(obj, "usage_metadata", None)
    if usage is None and hasattr(obj, "response"):
        usage = getattr(obj.response, "usage_metadata", None)

    def _to_int(v: Any) -> int:
        return int(v) if isinstance(v, (int, float)) else 0

    prompt = _to_int(getattr(usage, "prompt_token_count", 0))
    candidates = _to_int(getattr(usage, "candidates_token_count", 0))
    thoughts = _to_int(getattr(usage, "thoughts_token_count", 0))
    cached = _to_int(getattr(usage, "cached_content_token_count", 0))
    total = _to_int(getattr(usage, "total_token_count", 0)) or (prompt + candidates + thoughts)
    return prompt, candidates, thoughts, cached, total


def _extract_response_text_and_diagnostics(response: Any) -> Tuple[str, Optional[str], Optional[str]]:
    """
    Extract non-thought output text along with candidate ``finish_reason`` and
    prompt ``block_reason`` so thinking summaries never pollute JSON parsing and
    truncated/blocked responses remain fully diagnosable.
    """
    finish_reason: Optional[str] = None
    block_reason: Optional[str] = None

    prompt_fb = getattr(response, "prompt_feedback", None)
    if prompt_fb is not None:
        raw_br = getattr(prompt_fb, "block_reason", None)
        if raw_br is not None:
            block_reason = str(getattr(raw_br, "name", raw_br))

    candidates = getattr(response, "candidates", None) or []
    non_thought_chunks: List[str] = []
    if candidates:
        cand = candidates[0]
        raw_fr = getattr(cand, "finish_reason", None)
        if raw_fr is not None:
            finish_reason = str(getattr(raw_fr, "name", raw_fr))
        content = getattr(cand, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            if getattr(part, "thought", False):
                continue
            ptxt = getattr(part, "text", None)
            if isinstance(ptxt, str) and ptxt:
                non_thought_chunks.append(ptxt)

    if non_thought_chunks:
        return "".join(non_thought_chunks), finish_reason, block_reason

    try:
        fallback_text = getattr(response, "text", None) or ""
    except Exception:
        fallback_text = ""
    return str(fallback_text), finish_reason, block_reason


def generate_content_with_telemetry(
    contents: List[Any],
    *,
    model_name: Optional[str] = None,
    thinking_level: Optional[str] = None,
    json_mode: bool = True,
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    response_json_schema: Optional[Dict[str, Any]] = None,
    pricing: Optional[Dict[str, Any]] = None,
) -> Tuple[str, Dict[str, Any]]:
    """
    Execute a SINGLE bounded multimodal Gemini API request with exact per-attempt
    telemetry recording (both successes and failures are logged in ``_session_telemetry``).

    Retry orchestration and budget enforcement are owned exclusively by ``BatchRunner``.
    """
    global _last_telemetry
    current_model = model_name or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    current_thinking = thinking_level or os.environ.get("GEMINI_THINKING_LEVEL", DEFAULT_THINKING_LEVEL)
    active_pricing = pricing or GEMINI_38_FLASH_PRICING
    is_gemini_3 = "3.8" in current_model.lower() or "gemini-3" in current_model.lower()

    cfg_kwargs: Dict[str, Any] = {
        "model_name": current_model,
        "json_mode": json_mode,
        "thinking_level": current_thinking,
        "max_output_tokens": max_output_tokens,
    }
    if response_json_schema is not None:
        cfg_kwargs["response_json_schema"] = response_json_schema
    config = build_generation_config(**cfg_kwargs)
    client = get_genai_client()

    t0 = time.time()
    try:
        response = client.models.generate_content(
            model=current_model,
            contents=contents,
            config=config,
        )
        duration = time.time() - t0
        response_text, finish_reason, block_reason = _extract_response_text_and_diagnostics(response)
        prompt_tokens, candidates_tokens, thoughts_tokens, cached_tokens, total_tokens = _extract_usage_counts(response)
        call_cost = calculate_cost_usd(
            prompt_tokens=prompt_tokens,
            candidates_tokens=candidates_tokens,
            thoughts_tokens=thoughts_tokens,
            cached_tokens=cached_tokens,
            pricing=active_pricing,
        )

        telemetry = {
            "calls": 1,
            "status": "success",
            "provider": get_active_provider(),
            "model_identifier": current_model,
            "thinking_level": current_thinking if is_gemini_3 else None,
            "max_output_tokens": int(max_output_tokens),
            "finish_reason": finish_reason,
            "block_reason": block_reason,
            "prompt_tokens": prompt_tokens,
            "candidates_tokens": candidates_tokens,
            "thoughts_tokens": thoughts_tokens,
            "cached_tokens": cached_tokens,
            "total_tokens": total_tokens,
            "estimated_cost_usd": call_cost,
            "duration_s": round(duration, 3),
        }
        _last_telemetry = telemetry

        _session_telemetry["calls"] += 1
        _session_telemetry["prompt_tokens"] += prompt_tokens
        _session_telemetry["candidates_tokens"] += candidates_tokens
        _session_telemetry["thoughts_tokens"] += thoughts_tokens
        _session_telemetry["cached_tokens"] += cached_tokens
        _session_telemetry["total_tokens"] += total_tokens
        _session_telemetry["estimated_cost_usd"] = round(
            _session_telemetry["estimated_cost_usd"] + call_cost, 6
        )
        _session_telemetry["invocations"].append(telemetry)

        return response_text, telemetry

    except Exception as exc:
        duration = time.time() - t0
        prompt_tokens, candidates_tokens, thoughts_tokens, cached_tokens, total_tokens = _extract_usage_counts(exc)
        call_cost = calculate_cost_usd(
            prompt_tokens=prompt_tokens,
            candidates_tokens=candidates_tokens,
            thoughts_tokens=thoughts_tokens,
            cached_tokens=cached_tokens,
            pricing=active_pricing,
        )
        failed_telemetry = {
            "calls": 1,
            "status": "failed",
            "provider": get_active_provider(),
            "model_identifier": current_model,
            "thinking_level": current_thinking if is_gemini_3 else None,
            "max_output_tokens": int(max_output_tokens),
            "prompt_tokens": prompt_tokens,
            "candidates_tokens": candidates_tokens,
            "thoughts_tokens": thoughts_tokens,
            "cached_tokens": cached_tokens,
            "total_tokens": total_tokens,
            "estimated_cost_usd": call_cost,
            "duration_s": round(duration, 3),
            "error_type": type(exc).__name__,
        }
        _last_telemetry = failed_telemetry

        _session_telemetry["calls"] += 1
        _session_telemetry["failed_calls"] += 1
        _session_telemetry["prompt_tokens"] += prompt_tokens
        _session_telemetry["candidates_tokens"] += candidates_tokens
        _session_telemetry["thoughts_tokens"] += thoughts_tokens
        _session_telemetry["cached_tokens"] += cached_tokens
        _session_telemetry["total_tokens"] += total_tokens
        _session_telemetry["estimated_cost_usd"] = round(
            _session_telemetry["estimated_cost_usd"] + call_cost, 6
        )
        _session_telemetry["invocations"].append(failed_telemetry)
        raise
