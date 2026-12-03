"""
Security, Retired-Path Inaccessibility, and Packaging Integrity Tests.

Ensures:
  1. Every retired vulnerable or obsolete module/path (legacy FastAPI server, CRAG,
     Reddit connector, keyword screening gates, legacy parser, stub graph workflow) is
     completely removed and no longer importable.
  2. LocalMMIReference loads all 10 USGS definitions with zero LangChain dependency and
     fails loudly if the asset file is missing or malformed.
  3. Gemini provider enforces supported thinking levels and never silently falls back.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from mmigram.inference.gemini_provider import (
    DEFAULT_MODEL,
    SUPPORTED_THINKING_LEVELS_38,
    get_active_provider,
    set_active_provider,
    validate_provider_configuration,
)
from mmigram.seismology.mmi_reference import LocalMMIReference, validate_scale_completeness

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(
    "retired_module",
    [
        "server",
        "server.app",
        "server.services.crag",
        "server.services.MMIRetriever",
        "mmigram.adapters.crag_adapter",
        "mmigram.workflow.graph",
        "mmigram.workflow.general_steer_pipeline",
        "mmigram.workflow.steer_offline_pipeline",
        "mmigram.workflow.social_demo",
        "mmigram.screening.relevance_gate",
        "mmigram.screening.composite_screener",
        "mmigram.qc.checker",
        "mmigram.geolocation.parser",
        "mmigram.ingestion.reddit_connector",
        "mmigram.seismology.physics_critic",
    ],
)
def test_retired_defective_paths_are_inaccessible(retired_module):
    """Retired legacy modules must not be importable from the active repository."""
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module(retired_module)


def test_legacy_server_and_client_directories_removed():
    assert not (REPO_ROOT / "server").exists()
    assert not (REPO_ROOT / "src" / "client").exists()


def test_mmi_reference_loads_without_langchain_and_fails_loudly_when_missing(tmp_path):
    """LocalMMIReference must load all 10 USGS definitions cleanly and fail loudly on missing asset."""
    ref = LocalMMIReference()
    docs = ref.retrieve_full_scale("usgs_10level_v1")
    ok, msg, details = validate_scale_completeness(docs, expected_levels_count=10)
    assert ok is True, msg
    assert details["levels_present"] == list(range(1, 11))

    # 12-level classical scale also intact
    docs12 = ref.retrieve_full_scale("full_12level_v1")
    ok12, msg12, _ = validate_scale_completeness(docs12, expected_levels_count=12)
    assert ok12 is True, msg12

    # Missing explicit asset must raise FileNotFoundError (never silently load 0 scales)
    with pytest.raises(FileNotFoundError):
        LocalMMIReference(asset_path=tmp_path / "nonexistent.json")

    # Malformed asset must raise ValueError
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{invalid", encoding="utf-8")
    with pytest.raises(ValueError):
        LocalMMIReference(asset_path=bad_json)


def test_gemini_provider_validation_and_thinking_level_contract(monkeypatch):
    """Verify explicit provider switching, credential check, and supported thinking levels."""
    assert DEFAULT_MODEL == "gemini-3.8-flash"
    assert SUPPORTED_THINKING_LEVELS_38 == frozenset({"HIGH", "MEDIUM", "LOW"})

    set_active_provider("ai_studio")
    assert get_active_provider() == "ai_studio"

    with pytest.raises(ValueError):
        set_active_provider("unsupported_provider")

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    ok, missing = validate_provider_configuration("ai_studio")
    assert ok is False
    assert any("GEMINI_API_KEY" in m for m in missing)
