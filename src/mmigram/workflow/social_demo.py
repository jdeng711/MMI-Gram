"""
Lightweight Local CLI Workflow for Manual Social Media Earthquake Photograph Demonstration.

Designed for curated qualitative demonstrations (Harvard EPS 55) using the trusted
local CLI and Google AI Studio (Gemini 3.8 Flash HIGH) + 10 local USGS MMI reference
definitions, without automated scraping or exposing the un-remediated web server.

Scientific Guarantees:
  - Never invents missing coordinates, timestamps, or MMI estimates.
  - Supports explicit abstention (mmi_estimation = null) on irrelevant/insufficient inputs.
  - Preserves raw, uncalibrated model confidence (is_calibrated = False).
  - Separates direct visual/caption evidence from structural vulnerability and model caveats.
  - Enforces explicit --live --confirm-live-api gating to prevent accidental paid calls.
"""

from __future__ import annotations
import html
import hashlib
import json
import mimetypes
import os
import re
import sys
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from ..core.state import (
    Coordinates,
    LocationContext,
    MMIEstimationResult,
    StructuralDamageAssessment,
)
from ..geolocation.parser import extract_coordinates_from_text
from ..geolocation.validator import validate_coordinates
from ..qc.checker import evaluate_quality
from ..screening.authenticity_gate import AuthenticityGate
from ..screening.recycled_gate import RecycledMediaGate
from ..screening.temporal_gate import TemporalGate
from ..seismology.mmi_reference import LocalMMIReference
from ..seismology.physics_critic import PhysicsCritic
from ..seismology.rrup_calculator import RrupCalculator
from ..seismology.usgs_products import USGSProductProvider

REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass
class ManualSocialPhotoInput:
    """Metadata container for a manually selected social media photograph."""
    image_path: str
    case_id: Optional[str] = None
    category: Optional[str] = None
    source_url: Optional[str] = None
    caption: Optional[str] = None
    reported_timestamp: Optional[str] = None
    event_id: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    source_attribution: Optional[str] = None
    is_synthetic_dryrun_fixture: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


SOCIAL_DEMO_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "is_earthquake_relevant": {"type": "boolean"},
        "abstained": {"type": "boolean"},
        "abstention_reason": {"type": ["string", "null"]},
        "damage_description": {"type": "string"},
        "mmi_estimation": {"type": ["number", "null"]},
        "raw_uncalibrated_confidence": {"type": ["number", "null"], "minimum": 0.0, "maximum": 1.0},
        "supporting_evidence": {"type": "array", "items": {"type": "string"}},
        "structural_vulnerabilities": {"type": "array", "items": {"type": "string"}},
        "building_type": {"type": "string"},
        "building_materials": {"type": "string"},
        "fault_displacement_or_ground_failure": {"type": "boolean"},
        "location_clue_text": {"type": ["string", "null"]},
        "model_inferred_coordinates": {
            "type": ["array", "null"],
            "items": {"type": "number"},
        },
        "scientific_limitations": {"type": "array", "items": {"type": "string"}},
        "reasoning": {"type": "string"},
    },
    "required": [
        "is_earthquake_relevant",
        "abstained",
        "damage_description",
        "mmi_estimation",
        "raw_uncalibrated_confidence",
        "supporting_evidence",
        "structural_vulnerabilities",
        "fault_displacement_or_ground_failure",
        "scientific_limitations",
        "reasoning",
    ],
}


def _detect_mime_type(path: Path) -> str:
    ext = path.suffix.lower()
    mapping = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }
    if ext in mapping:
        return mapping[ext]
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "image/jpeg"


def _compute_image_metadata(path: Path) -> Dict[str, Any]:
    raw = path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    width, height = None, None
    try:
        from PIL import Image
        with Image.open(path) as im:
            width, height = im.size
    except Exception:
        pass
    return {
        "file_path": str(path),
        "file_name": path.name,
        "file_size_bytes": len(raw),
        "mime_type": _detect_mime_type(path),
        "width_px": width,
        "height_px": height,
        "sha256": sha256,
    }


def _build_local_physics_critic(event_id: Optional[str]) -> Optional[PhysicsCritic]:
    if not event_id or event_id.lower() in ("unknown", "none"):
        return None
    provider = USGSProductProvider(allow_live_download=False)
    rupture_data = provider.get_rupture(event_id)
    if not rupture_data:
        cand = REPO_ROOT / "data" / "events" / event_id / "usgs" / "rupture.json"
        if cand.exists():
            try:
                rupture_data = json.loads(cand.read_text(encoding="utf-8"))
            except Exception:
                rupture_data = None
    if not rupture_data:
        return None
    calc = RrupCalculator(rupture_geojson=rupture_data)
    return PhysicsCritic(rrup_calculator=calc, rupture_geojson=rupture_data)


class ManualSocialMediaWorkflow:
    """
    Executes audited macroseismic interpretation on manually selected social media photographs.
    Defaults strictly to dry_run=True ($0.00 cost) unless live execution is explicitly confirmed.
    """

    def __init__(
        self,
        dry_run: bool = True,
        allow_live_api: bool = False,
        model_name: str = "gemini-3.8-flash",
        thinking_level: str = "HIGH",
        provider: str = "ai_studio",
    ):
        self.dry_run = dry_run
        self.allow_live_api = allow_live_api
        self.model_name = model_name
        self.thinking_level = thinking_level
        self.provider = provider

        if not self.dry_run and not self.allow_live_api:
            raise PermissionError(
                "Live inference on social media photographs requires explicit --confirm-live-api."
            )

        self.mmi_ref = LocalMMIReference()
        self.mmi_docs = self.mmi_ref.retrieve_full_scale("usgs_10level_v1")
        self.recycled_gate = RecycledMediaGate()
        self.authenticity_gate = AuthenticityGate(allow_live_api=False, provider=provider)

    def _resolve_location_provenance(
        self,
        item: ManualSocialPhotoInput,
        model_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Determine coordinates without ever inventing missing geolocation."""
        user_coords: Optional[Coordinates] = None
        if item.latitude is not None and item.longitude is not None:
            raw_uc = Coordinates(
                latitude=float(item.latitude),
                longitude=float(item.longitude),
                source="user_provided",
                confidence=1.0,
                is_authoritative=False,
                precision_level="user_supplied_point",
                is_within_regional_bounds=True,
            )
            user_coords = validate_coordinates(raw_uc, region_bounds=None)

        caption_coords: Optional[Coordinates] = None
        if item.caption:
            parsed = extract_coordinates_from_text(item.caption)
            if parsed is not None:
                raw_cc = Coordinates(
                    latitude=parsed.latitude,
                    longitude=parsed.longitude,
                    source="caption_parsed",
                    confidence=0.8,
                    is_authoritative=False,
                    precision_level=getattr(parsed, "precision_level", "caption_coordinates"),
                    is_within_regional_bounds=True,
                )
                caption_coords = validate_coordinates(raw_cc, region_bounds=None)

        model_coords: Optional[Coordinates] = None
        if model_payload and isinstance(model_payload.get("model_inferred_coordinates"), list):
            mc = model_payload["model_inferred_coordinates"]
            if len(mc) >= 2 and mc[0] is not None and mc[1] is not None:
                try:
                    lat_m, lon_m = float(mc[0]), float(mc[1])
                    raw_mc = Coordinates(
                        latitude=lat_m,
                        longitude=lon_m,
                        source="model_inferred_unverified",
                        confidence=0.5,
                        is_authoritative=False,
                        precision_level="model_visual_guess",
                        is_within_regional_bounds=True,
                    )
                    model_coords = validate_coordinates(raw_mc, region_bounds=None)
                except (ValueError, TypeError):
                    model_coords = None

        if user_coords and user_coords.is_valid:
            active = user_coords
            prov_label = "USER_PROVIDED (Explicit coordinates supplied with photo)"
        elif caption_coords and caption_coords.is_valid:
            active = caption_coords
            prov_label = "CAPTION_PARSED (Extracted from accompanying caption text; unverified)"
        elif model_coords and model_coords.is_valid:
            active = model_coords
            prov_label = "MODEL_INFERRED_UNVERIFIED (Visual/caption inference; requires human verification)"
        else:
            active = None
            prov_label = "UNKNOWN (Not provided and not invented)"

        return {
            "active_coordinates": active.to_dict() if active else None,
            "user_provided_coordinates": user_coords.to_dict() if user_coords else None,
            "caption_parsed_coordinates": caption_coords.to_dict() if caption_coords else None,
            "model_inferred_coordinates": model_coords.to_dict() if model_coords else None,
            "location_clue_text": (model_payload or {}).get("location_clue_text"),
            "provenance_status": prov_label,
            "is_authoritative": False,
        }

    def _invoke_gemini_live(self, item: ManualSocialPhotoInput, img_meta: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Execute live Gemini 3.8 Flash HIGH inference using local AI Studio configuration."""
        server_dir = REPO_ROOT / "server"
        if server_dir.exists() and str(server_dir) not in sys.path:
            sys.path.insert(0, str(server_dir))

        from ..adapters.gemini_provider import set_active_provider, validate_provider_configuration
        set_active_provider(self.provider)
        ok, missing = validate_provider_configuration(self.provider)
        if not ok:
            raise RuntimeError(f"Provider '{self.provider}' configuration incomplete: {missing}")

        os.environ["GEMINI_PROVIDER"] = self.provider
        os.environ["GEMINI_MODEL"] = self.model_name
        os.environ["GEMINI_THINKING_LEVEL"] = self.thinking_level
        os.environ["ENABLE_LIVE_GEOCODING"] = "false"

        from services.manage_model import Part, get_response, reset_session_telemetry, get_session_telemetry
        reset_session_telemetry()

        mmi_ref_text = "\n\n".join(doc.page_content for doc in self.mmi_docs)
        known_coord_str = (
            f"{item.latitude}, {item.longitude}"
            if (item.latitude is not None and item.longitude is not None)
            else "UNREPORTED (do not invent)"
        )

        prompt = f"""
You are a cautious seismologist evaluating a single manually selected social media photograph
for potential macroseismic (Modified Mercalli Intensity, MMI) evidence.

STRICT SCIENTIFIC RULES:
1. Do NOT invent coordinates, timestamps, building types, or shaking causes not visible in the image or stated in metadata.
2. If the image is unrelated to an earthquake (e.g., normal scenery, food, pet, screenshot without damage, meme) OR lacks usable macroseismic indicators, you MUST abstain: set "abstained": true and "mmi_estimation": null.
3. Account for structural vulnerability (e.g., unreinforced masonry, brick-nogging, non-ductile frames, buildings under construction) and explicitly list identified vulnerabilities.
4. Distinguish permanent ground displacement / fault rupture / liquefaction from vibratory structural shaking.
5. Report raw, uncalibrated confidence in [0.0, 1.0].

SUPPLIED METADATA:
- Event ID: {item.event_id or "UNREPORTED"}
- Source Attribution: {item.source_attribution or "UNREPORTED"}
- Source URL: {item.source_url or "UNREPORTED"}
- Reported Timestamp: {item.reported_timestamp or "UNREPORTED"}
- Known Coordinates: {known_coord_str}
- Caption: {item.caption or "UNREPORTED"}

OFFICIAL USGS 10-LEVEL MMI DEFINITIONS (Reference Grounding):
{mmi_ref_text}

Respond ONLY with a valid JSON object matching this exact schema:
{json.dumps(SOCIAL_DEMO_SCHEMA, indent=2)}
"""
        img_bytes = Path(item.image_path).read_bytes()
        contents = [
            Part.from_text(prompt),
            Part.from_bytes(data=img_bytes, mime_type=img_meta["mime_type"]),
        ]
        raw_resp = get_response(
            contents,
            json_mode=True,
            model_name=self.model_name,
            thinking_level=self.thinking_level,
        )
        try:
            parsed = json.loads(raw_resp)
        except json.JSONDecodeError:
            m = re.search(r"\{.*\}", raw_resp, re.DOTALL)
            if not m:
                raise ValueError(f"Could not parse JSON from Gemini response: {raw_resp[:300]}")
            parsed = json.loads(m.group())

        telemetry = get_session_telemetry()
        return parsed, telemetry

    def analyze_photo(self, item: ManualSocialPhotoInput) -> Dict[str, Any]:
        """Analyze one manually selected social media photograph (dry-run or live)."""
        img_path = Path(item.image_path).resolve()
        if not img_path.exists():
            raise FileNotFoundError(f"Photograph not found: {img_path}")

        img_meta = _compute_image_metadata(img_path)
        dup_res = self.recycled_gate.check(img_path)
        auth_res = self.authenticity_gate.check(
            file_path=img_path,
            extracted_text=item.caption or "",
        )
        temp_res = TemporalGate(origin_time_utc="2025-03-28T06:20:52Z").check(
            file_path=img_path,
            extracted_text=f"{item.reported_timestamp or ''} {item.caption or ''}",
        )

        physics_warnings: List[str] = []
        qc_warnings: List[str] = []

        if self.dry_run:
            # Dry-run deterministic preview ($0.00 API cost)
            is_neg = (item.category == "irrelevant_negative_control")
            model_payload = {
                "is_earthquake_relevant": not is_neg,
                "abstained": True,
                "abstention_reason": "DRY-RUN PREVIEW: Live Gemini API call not authorized/executed ($0.00 spent).",
                "damage_description": (
                    f"[DRY-RUN PREVIEW] Photograph staged for category '{item.category or 'unspecified'}'. "
                    "Execute with --live --confirm-live-api after supplying authentic photographs to obtain Gemini 3.8 Flash HIGH visual analysis."
                ),
                "mmi_estimation": None,
                "raw_uncalibrated_confidence": None,
                "supporting_evidence": [
                    f"Dry-run metadata verified: {img_meta['file_name']} ({img_meta['width_px']}x{img_meta['height_px']} px)",
                    f"10 local USGS MMI reference definitions (usgs_10level_v1) loaded and staged.",
                ],
                "structural_vulnerabilities": ["Not evaluated in dry-run mode (requires multimodal visual inspection)."],
                "building_type": "Not evaluated (Dry-Run)",
                "building_materials": "Not evaluated (Dry-Run)",
                "fault_displacement_or_ground_failure": (item.category == "permanent_fault_displacement"),
                "location_clue_text": None,
                "model_inferred_coordinates": None,
                "scientific_limitations": [
                    "Dry-run preview only: zero paid inference performed.",
                    "Single-photograph interpretation cannot establish regional intensity distribution without corroborating field data.",
                ],
                "reasoning": "Offline dry-run verification completed with zero network calls.",
            }
            telemetry = {
                "calls": 0,
                "prompt_tokens": 0,
                "candidates_tokens": 0,
                "thoughts_tokens": 0,
                "total_tokens": 0,
                "estimated_cost_usd": 0.0,
            }
        else:
            model_payload, telemetry = self._invoke_gemini_live(item, img_meta)

        # Normalize MMI safely (allow explicit abstention)
        abstained = bool(model_payload.get("abstained", False))
        raw_mmi = model_payload.get("mmi_estimation")
        mmi_val: Optional[float] = None
        if not abstained and raw_mmi is not None:
            try:
                parsed_mmi = float(raw_mmi)
                if 1.0 <= parsed_mmi <= 12.0:
                    mmi_val = parsed_mmi
            except (ValueError, TypeError):
                mmi_val = None
        if mmi_val is None:
            abstained = True

        raw_conf = model_payload.get("raw_uncalibrated_confidence")
        conf_val: Optional[float] = None
        if raw_conf is not None:
            try:
                pc = float(raw_conf)
                if 0.0 <= pc <= 1.0:
                    conf_val = pc
            except (ValueError, TypeError):
                conf_val = None

        loc_prov = self._resolve_location_provenance(item, model_payload=model_payload)
        active_c = loc_prov["active_coordinates"]
        lat = active_c["latitude"] if active_c else None
        lon = active_c["longitude"] if active_c else None

        # Run PhysicsCritic if local rupture.json exists for event_id
        rrup_km = None
        repi_km = None
        critic = _build_local_physics_critic(item.event_id)
        if critic is not None:
            ev_text = f"{item.caption or ''} {model_payload.get('damage_description', '')}"
            pe = critic.evaluate_observation(mmi=mmi_val, latitude=lat, longitude=lon, evidence_text=ev_text)
            rrup_km = pe.rrup_km
            repi_km = pe.repi_km
            if pe.plausibility_flags:
                physics_warnings.extend(pe.plausibility_flags)
            if pe.critic_notes:
                physics_warnings.append(pe.critic_notes)
        if model_payload.get("fault_displacement_or_ground_failure"):
            physics_warnings.append(
                "Permanent fault displacement or geotechnical ground failure indicated; displacement alone is not an index of vibratory ground shaking."
            )

        # Run QC Engine
        coords_obj = Coordinates(**active_c) if active_c else None
        loc_obj = LocationContext(
            coordinates=coords_obj,
            document_coordinates=Coordinates(**loc_prov["caption_parsed_coordinates"]) if loc_prov["caption_parsed_coordinates"] else None,
            model_coordinates=Coordinates(**loc_prov["model_inferred_coordinates"]) if loc_prov["model_inferred_coordinates"] else None,
            precision_level=active_c.get("precision_level", "unknown") if active_c else "unknown",
            has_exportable_site_coordinates=bool(loc_prov["user_provided_coordinates"]),
        )
        est_obj = MMIEstimationResult(
            mmi_value=mmi_val,
            confidence=conf_val,
            reasoning=model_payload.get("reasoning", ""),
            is_calibrated=False,
        )
        dmg_obj = StructuralDamageAssessment(
            building_type=model_payload.get("building_type", "Unspecified"),
            building_materials=model_payload.get("building_materials", "Unspecified"),
            visual_observations=model_payload.get("damage_description", ""),
        )
        qc_res = evaluate_quality(coordinates=coords_obj, estimation=est_obj, damage=dmg_obj, location=loc_obj)
        if qc_res.qc_flags:
            qc_warnings.extend([f"QC: {f}" for f in qc_res.qc_flags])
        if not item.reported_timestamp:
            qc_warnings.append("Reported timestamp is UNREPORTED (not invented; origin attribution requires human check).")
        if not dup_res.is_unique:
            qc_warnings.append(f"Duplicate media: {dup_res.reason}")
        if not auth_res.is_authentic_candidate:
            qc_warnings.append(f"Authenticity heuristic warning: {auth_res.reason}")
        if not temp_res.is_valid:
            qc_warnings.append(f"Temporal check warning: {temp_res.reason}")

        limitations = list(model_payload.get("scientific_limitations", []))
        standard_limitations = [
            "Single-source social media observation without independent engineering inspection or ShakeMap validation.",
            "Model confidence is raw and uncalibrated (is_calibrated: false); not an empirical error bar.",
        ]
        for sl in standard_limitations:
            if sl not in limitations:
                limitations.append(sl)

        return {
            "case_id": item.case_id or img_path.stem,
            "category": item.category or "unspecified",
            "execution_mode": "dry_run" if self.dry_run else "live",
            "is_synthetic_dryrun_fixture": item.is_synthetic_dryrun_fixture,
            "model_identifier": f"{self.provider}:{self.model_name} [Thinking:{self.thinking_level}]" if not self.dry_run else "dry_run_no_api_call",
            "reference_grounding": f"10 local USGS MMI definitions ({len(self.mmi_docs)} levels, usgs_10level_v1)",
            "original_photograph": {
                **img_meta,
                "perceptual_dhash": dup_res.perceptual_hash,
                "duplicate_status": dup_res.status,
            },
            "supplied_metadata": {
                "source_url": item.source_url or "UNREPORTED",
                "caption": item.caption or "UNREPORTED",
                "reported_timestamp": item.reported_timestamp or "UNREPORTED (not invented)",
                "event_id": item.event_id or "UNREPORTED",
                "source_attribution": item.source_attribution or "UNREPORTED",
            },
            "ai_damage_description": model_payload.get("damage_description", ""),
            "mmi_result": {
                "status": "ABSTAINED" if abstained else "ESTIMATED",
                "mmi_estimation": mmi_val,
                "abstention_reason": model_payload.get("abstention_reason") if abstained else None,
                "raw_uncalibrated_confidence": conf_val,
                "is_calibrated": False,
            },
            "supporting_evidence": model_payload.get("supporting_evidence", []),
            "identified_structural_vulnerabilities": model_payload.get("structural_vulnerabilities", []),
            "location_provenance": {
                **loc_prov,
                "rrup_km": rrup_km,
                "repi_km": repi_km,
            },
            "physics_and_qc_warnings": {
                "qc_status": qc_res.qc_status,
                "physics_warnings": physics_warnings,
                "qc_warnings": qc_warnings,
            },
            "scientific_limitations": limitations,
            "reasoning": model_payload.get("reasoning", ""),
            "token_usage": telemetry,
        }

    def analyze_manifest(
        self,
        manifest_path: Union[str, Path],
        output_dir: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """Run the workflow across a JSON list/manifest of manually selected photographs."""
        mp = Path(manifest_path).resolve()
        raw_manifest = json.loads(mp.read_text(encoding="utf-8"))
        entries = raw_manifest.get("examples", raw_manifest) if isinstance(raw_manifest, dict) else raw_manifest

        results = []
        for entry in entries:
            img_p = Path(entry["image_path"])
            if not img_p.is_absolute():
                cand_rel = (mp.parent / img_p).resolve()
                img_p = cand_rel if cand_rel.exists() else (REPO_ROOT / img_p).resolve()

            item = ManualSocialPhotoInput(
                image_path=str(img_p),
                case_id=entry.get("case_id"),
                category=entry.get("category"),
                source_url=entry.get("source_url"),
                caption=entry.get("caption"),
                reported_timestamp=entry.get("reported_timestamp"),
                event_id=entry.get("event_id"),
                latitude=entry.get("latitude"),
                longitude=entry.get("longitude"),
                source_attribution=entry.get("source_attribution"),
                is_synthetic_dryrun_fixture=bool(entry.get("is_synthetic_dryrun_fixture", False)),
            )
            results.append(self.analyze_photo(item))

        total_cost = sum(r.get("token_usage", {}).get("estimated_cost_usd", 0.0) for r in results)
        summary = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "execution_mode": "dry_run" if self.dry_run else "live",
            "total_photographs": len(results),
            "estimated_count": sum(1 for r in results if r["mmi_result"]["status"] == "ESTIMATED"),
            "abstained_count": sum(1 for r in results if r["mmi_result"]["status"] == "ABSTAINED"),
            "total_estimated_cost_usd": round(total_cost, 6),
            "results": results,
        }

        if output_dir is not None:
            out_d = Path(output_dir).resolve()
            out_d.mkdir(parents=True, exist_ok=True)
            (out_d / "social_demo_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
            (out_d / "social_demo_report.md").write_text(render_markdown_report(summary, out_d), encoding="utf-8")
            (out_d / "social_demo_report.html").write_text(render_html_report(summary, out_d), encoding="utf-8")

        return summary


def format_console_card(rec: Dict[str, Any]) -> str:
    """Render a clean terminal summary card showing all 9 required inspection fields."""
    mmi_r = rec["mmi_result"]
    mmi_str = f"MMI {mmi_r['mmi_estimation']}" if mmi_r["mmi_estimation"] is not None else f"ABSTAINED ({mmi_r.get('abstention_reason') or 'insufficient evidence'})"
    conf_str = f"{mmi_r['raw_uncalibrated_confidence']:.2f} (RAW / UNCALIBRATED)" if mmi_r["raw_uncalibrated_confidence"] is not None else "N/A"
    loc = rec["location_provenance"]
    c = loc.get("active_coordinates")
    coord_str = f"({c['latitude']:.4f}, {c['longitude']:.4f})" if c else "UNKNOWN (not invented)"
    rrup_str = f" | Rrup={loc['rrup_km']:.2f} km" if loc.get("rrup_km") is not None else ""
    photo = rec["original_photograph"]
    meta = rec["supplied_metadata"]

    lines = [
        "=" * 84,
        f"CASE: {rec['case_id']} | CATEGORY: {rec['category']} | MODE: {rec['execution_mode'].upper()}",
        f"1. Photograph:      {photo['file_path']} ({photo['width_px']}x{photo['height_px']} px, SHA256: {photo['sha256'][:12]}...)",
        f"2. Metadata:        Event={meta['event_id']} | Source={meta['source_attribution']} | Time={meta['reported_timestamp']}",
        f"                    URL={meta['source_url']}",
        f"                    Caption={meta['caption']}",
        f"3. Damage Desc.:    {rec['ai_damage_description']}",
        f"4. MMI / Abstain:   {mmi_str}",
        f"5. Raw Confidence:  {conf_str}",
        f"6. Evidence:        {'; '.join(rec['supporting_evidence']) or 'None'}",
        f"7. Vulnerabilities: {'; '.join(rec['identified_structural_vulnerabilities']) or 'None noted'}",
        f"8. Location Prov.:  {coord_str} — {loc['provenance_status']}{rrup_str}",
        f"9. Physics & QC:    QC={rec['physics_and_qc_warnings']['qc_status']} | Physics={rec['physics_and_qc_warnings']['physics_warnings'] or 'None'} | QC Warnings={rec['physics_and_qc_warnings']['qc_warnings'] or 'None'}",
        f"10. Limitations:    {'; '.join(rec['scientific_limitations'])}",
        "=" * 84,
    ]
    return "\n".join(lines)


def render_markdown_report(summary: Dict[str, Any], out_dir: Path) -> str:
    lines = [
        "# MMI-Gram Manual Social Media Demonstration Report",
        "",
        f"- **Execution Mode:** `{summary['execution_mode'].upper()}`",
        f"- **Photographs Analyzed:** {summary['total_photographs']} (Estimated: {summary['estimated_count']}, Abstained: {summary['abstained_count']})",
        f"- **Total API Cost:** ${summary['total_estimated_cost_usd']:.6f} USD",
        "",
    ]
    for rec in summary["results"]:
        photo = rec["original_photograph"]
        try:
            rel_img = os.path.relpath(photo["file_path"], out_dir)
        except Exception:
            rel_img = photo["file_path"]
        meta = rec["supplied_metadata"]
        mmi_r = rec["mmi_result"]
        loc = rec["location_provenance"]
        c = loc.get("active_coordinates")
        coord_str = f"{c['latitude']:.4f}, {c['longitude']:.4f}" if c else "UNKNOWN (not invented)"

        lines.extend([
            f"## {rec['case_id']} (`{rec['category']}`)",
            "",
            f"![{photo['file_name']}]({rel_img})",
            "",
            f"- **Original Photograph:** `{photo['file_name']}` ({photo['width_px']}x{photo['height_px']} px, SHA-256 `{photo['sha256'][:12]}...`)",
            f"- **Source Metadata:** Attribution: `{meta['source_attribution']}` | Event: `{meta['event_id']}` | Timestamp: `{meta['reported_timestamp']}` | URL: `{meta['source_url']}`",
            f"- **Original Caption:** {meta['caption']}",
            f"- **AI Damage Description:** {rec['ai_damage_description']}",
            f"- **Estimated MMI / Abstention:** **{mmi_r['status']}** ({mmi_r['mmi_estimation'] if mmi_r['mmi_estimation'] is not None else mmi_r.get('abstention_reason')})",
            f"- **Raw Uncalibrated Confidence:** `{mmi_r['raw_uncalibrated_confidence']}` (`is_calibrated: false`)",
            f"- **Supporting Evidence:** {'; '.join(rec['supporting_evidence'])}",
            f"- **Structural Vulnerabilities:** {'; '.join(rec['identified_structural_vulnerabilities'])}",
            f"- **Location Provenance:** `{coord_str}` — {loc['provenance_status']}" + (f" (`Rrup={loc['rrup_km']:.2f} km`)" if loc.get("rrup_km") is not None else ""),
            f"- **Physics & QC Warnings:** QC=`{rec['physics_and_qc_warnings']['qc_status']}` | Physics: {rec['physics_and_qc_warnings']['physics_warnings']} | QC: {rec['physics_and_qc_warnings']['qc_warnings']}",
            f"- **Scientific Limitations:** {'; '.join(rec['scientific_limitations'])}",
            "",
        ])
    return "\n".join(lines)


def render_html_report(summary: Dict[str, Any], out_dir: Path) -> str:
    """Generate a self-contained static HTML side-by-side demonstration page (no web server required)."""
    cards_html = []
    for rec in summary["results"]:
        photo = rec["original_photograph"]
        try:
            rel_img = os.path.relpath(photo["file_path"], out_dir)
        except Exception:
            rel_img = photo["file_path"]
        meta = rec["supplied_metadata"]
        mmi_r = rec["mmi_result"]
        loc = rec["location_provenance"]
        c = loc.get("active_coordinates")
        coord_str = f"{c['latitude']:.4f}, {c['longitude']:.4f}" if c else "UNKNOWN (not invented)"
        badge_cls = "badge-est" if mmi_r["status"] == "ESTIMATED" else "badge-abs"
        mmi_disp = f"MMI {mmi_r['mmi_estimation']}" if mmi_r["mmi_estimation"] is not None else "ABSTAINED"
        conf_disp = f"{mmi_r['raw_uncalibrated_confidence']:.2f} (Raw, Uncalibrated)" if mmi_r["raw_uncalibrated_confidence"] is not None else "N/A"

        ev_li = "".join(f"<li>{html.escape(str(x))}</li>" for x in rec["supporting_evidence"])
        vuln_li = "".join(f"<li>{html.escape(str(x))}</li>" for x in rec["identified_structural_vulnerabilities"])
        lim_li = "".join(f"<li>{html.escape(str(x))}</li>" for x in rec["scientific_limitations"])
        pw = rec["physics_and_qc_warnings"]["physics_warnings"] + rec["physics_and_qc_warnings"]["qc_warnings"]
        warn_li = "".join(f"<li>{html.escape(str(x))}</li>" for x in pw) or "<li>None</li>"

        cards_html.append(f"""
        <div class="card">
          <div class="card-header">
            <div>
              <strong>{html.escape(str(rec['case_id']))}</strong>
              <span class="cat">{html.escape(str(rec['category']))}</span>
            </div>
            <span class="badge {badge_cls}">{html.escape(mmi_disp)}</span>
          </div>
          <div class="card-body">
            <div class="photo-col">
              <img src="{html.escape(rel_img)}" alt="{html.escape(photo['file_name'])}" />
              <div class="meta-box">
                <div><b>File:</b> {html.escape(photo['file_name'])} ({photo['width_px']}×{photo['height_px']})</div>
                <div><b>Attribution:</b> {html.escape(str(meta['source_attribution']))}</div>
                <div><b>Timestamp:</b> {html.escape(str(meta['reported_timestamp']))}</div>
                <div><b>Event ID:</b> {html.escape(str(meta['event_id']))}</div>
                <div><b>Caption:</b> {html.escape(str(meta['caption']))}</div>
              </div>
            </div>
            <div class="info-col">
              <p><b>AI Damage Description:</b> {html.escape(str(rec['ai_damage_description']))}</p>
              <p><b>Raw Uncalibrated Confidence:</b> {html.escape(conf_disp)}</p>
              <p><b>Location Provenance:</b> {html.escape(coord_str)} — {html.escape(str(loc['provenance_status']))}</p>
              <p><b>Supporting Evidence:</b></p><ul>{ev_li}</ul>
              <p><b>Identified Structural Vulnerabilities:</b></p><ul>{vuln_li}</ul>
              <p><b>Physics & QC Warnings ({html.escape(rec['physics_and_qc_warnings']['qc_status'])}):</b></p><ul>{warn_li}</ul>
              <p><b>Scientific Limitations:</b></p><ul>{lim_li}</ul>
            </div>
          </div>
        </div>""")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>MMI-Gram Manual Social Media Demonstration ({html.escape(summary['execution_mode'].upper())})</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }}
  .banner {{ background: #1e293b; color: white; padding: 16px 20px; border-radius: 10px; margin-bottom: 20px; }}
  .card {{ background: white; border: 1px solid #cbd5e1; border-radius: 10px; margin-bottom: 20px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
  .card-header {{ display: flex; justify-content: space-between; align-items: center; padding: 12px 18px; background: #f1f5f9; border-bottom: 1px solid #cbd5e1; }}
  .cat {{ margin-left: 8px; font-size: 0.85em; color: #475569; background: #e2e8f0; padding: 2px 8px; border-radius: 999px; }}
  .badge {{ padding: 4px 12px; border-radius: 999px; font-weight: bold; font-size: 0.9em; }}
  .badge-est {{ background: #dcfce7; color: #166534; }}
  .badge-abs {{ background: #fef3c7; color: #92400e; }}
  .card-body {{ display: grid; grid-template-columns: 340px 1fr; gap: 20px; padding: 18px; }}
  .photo-col img {{ width: 100%; border-radius: 8px; border: 1px solid #cbd5e1; }}
  .meta-box {{ margin-top: 10px; font-size: 0.85em; color: #334155; background: #f8fafc; padding: 10px; border-radius: 6px; border: 1px solid #e2e8f0; line-height: 1.45; }}
  .info-col p {{ margin: 6px 0; font-size: 0.92em; line-height: 1.45; }}
  .info-col ul {{ margin: 4px 0 10px 18px; font-size: 0.88em; line-height: 1.4; }}
</style>
</head>
<body>
  <div class="banner">
    <h2 style="margin:0 0 6px 0;">MMI-Gram Manual Social Media Demonstration</h2>
    <div>Mode: <b>{html.escape(summary['execution_mode'].upper())}</b> | Photos: {summary['total_photographs']} | Estimated: {summary['estimated_count']} | Abstained: {summary['abstained_count']} | API Cost: ${summary['total_estimated_cost_usd']:.6f} USD</div>
  </div>
  {''.join(cards_html)}
</body>
</html>"""
