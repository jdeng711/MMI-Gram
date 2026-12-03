"""
Offline regression and integration tests for MMI-Gram Phase I Requirements Alignment:
  1. 5-priority geolocation with PDF hyperlink annotations, mapping URL parsing,
     SSRF-safe shortened link expansion, and optional cached Google Maps Geocoding API.
  2. Event-independent USGS ComCat product retrieval (`fetch-usgs`, `EventConfig.from_usgs`)
     for non-Myanmar earthquakes with local caching and explicit network authorization.
  3. Canonical ObservationRecord compatibility with MMIRrupPlotter (`plot-mmi-rrup`)
     and ShakeMapExporter (`agent_mmi_dat.json`).

All tests run 100% offline with zero live API or network calls.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pypdf
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, TextStringObject

from mmigram.cartography.mmi_rrup_plotter import MMIRrupPlotter
from mmigram.cli import main as cli_main
from mmigram.core.models import EventConfig
from mmigram.geolocation.geocoding_adapter import GoogleMapsGeocodingAdapter
from mmigram.geolocation.url_resolver import MapURLResolver
from mmigram.ingestion.pdf_extractor import PDFExtractor
from mmigram.preprocess.coordinates import resolve_coordinates
from mmigram.review.queue import HumanReviewQueue
from mmigram.seismology.shakemap_exporter import ShakeMapExporter
from mmigram.seismology.usgs_products import USGSProductProvider
from mmigram.workflow.pipeline import MMIGramPipeline


def _make_pdf_with_text_and_links(path: Path, text: str, links: list[str] | None = None) -> Path:
    """Create a real local PDF with visible text and optional clickable /Link URI annotations."""
    writer = pypdf.PdfWriter()
    page = writer.add_blank_page(width=612, height=792)

    # Minimal Helvetica font and content stream so pypdf extracts visible text cleanly
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
    )

    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    lines = escaped.splitlines() or [""]
    stream_cmds = ["BT", "/F1 12 Tf", "72 720 Td"]
    for idx, line in enumerate(lines):
        if idx > 0:
            stream_cmds.append("0 -16 Td")
        stream_cmds.append(f"({line}) Tj")
    stream_cmds.append("ET")
    stream = pypdf.generic.DecodedStreamObject()
    stream.set_data("\n".join(stream_cmds).encode("latin-1", errors="ignore"))
    page[NameObject("/Contents")] = writer._add_object(stream)

    if links:
        annots = ArrayObject()
        for idx, uri in enumerate(links):
            annot = DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Annot"),
                    NameObject("/Subtype"): NameObject("/Link"),
                    NameObject("/Rect"): ArrayObject(
                        [FloatObject(72), FloatObject(680 - idx * 20), FloatObject(300), FloatObject(695 - idx * 20)]
                    ),
                    NameObject("/A"): DictionaryObject(
                        {
                            NameObject("/S"): NameObject("/URI"),
                            NameObject("/URI"): TextStringObject(uri),
                        }
                    ),
                }
            )
            annots.append(writer._add_object(annot))
        page[NameObject("/Annots")] = annots

    with open(path, "wb") as f:
        writer.write(f)
    return path


def _turkey_mock_event_summary() -> dict:
    return {
        "id": "us6000jllz",
        "properties": {
            "title": "M 7.8 - Pazarcik earthquake, Kahramanmaras earthquake sequence",
            "place": "Pazarcik, Turkey",
            "mag": 7.8,
            "magType": "mww",
            "time": 1675646254342,
            "status": "reviewed",
            "type": "earthquake",
            "products": {
                "shakemap": [
                    {
                        "properties": {"version": "9"},
                        "contents": {
                            "download/rupture.json": {"url": "https://earthquake.usgs.gov/mock/rupture.json"},
                            "download/stationlist.json": {"url": "https://earthquake.usgs.gov/mock/stationlist.json"},
                            "download/attenuation_curves.json": {
                                "url": "https://earthquake.usgs.gov/mock/attenuation_curves.json"
                            },
                            "download/info.json": {"url": "https://earthquake.usgs.gov/mock/info.json"},
                            "download/grid.xml": {"url": "https://earthquake.usgs.gov/mock/grid.xml"},
                        },
                    }
                ]
            },
        },
        "geometry": {"type": "Point", "coordinates": [37.0143, 37.2256, 10.0]},
    }


def _turkey_mock_rupture() -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [
                        [
                            [
                                [36.90, 37.10, 0.0],
                                [37.30, 37.40, 0.0],
                                [37.30, 37.40, 15.0],
                                [36.90, 37.10, 15.0],
                                [36.90, 37.10, 0.0],
                            ]
                        ]
                    ],
                },
                "properties": {"rupture type": "rupture extent"},
            }
        ],
    }


def _turkey_mock_stationlist() -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [37.05, 37.25]},
                "properties": {
                    "station_type": "macroseismic",
                    "network": "DYFI",
                    "intensity": 8.4,
                    "distances": {"rrup": 5.2},
                },
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [37.50, 37.60]},
                "properties": {
                    "station_type": "macroseismic",
                    "network": "DYFI",
                    "intensity": 6.8,
                    "distances": {"rrup": 38.0},
                },
            },
        ],
    }


def _turkey_mock_attenuation() -> dict:
    return {
        "curves": {
            "distances": {"rrup": [1.0, 10.0, 50.0, 150.0]},
            "gmpe": {"soil": {"MMI": {"mean": [9.2, 8.1, 6.4, 4.7]}}},
        }
    }


def _mock_live_assessment_invoker(mmi: float = 8.2):
    def _invoke(prompt: str, prepared):
        payload = {
            "authenticity_assessment": "AUTHENTIC_CANDIDATE",
            "authenticity_reasoning": "Field engineering reconnaissance photo consistent with seismic damage.",
            "authenticity_indicators": [],
            "relevance_decision": "ESTIMABLE",
            "relevance_reasoning": "Clear structural damage observable in reinforced concrete frame.",
            "abstained": False,
            "abstention_reason": None,
            "damage_description": "Severe shear cracking and partial collapse of reinforced concrete columns.",
            "damage_mechanism": "shaking",
            "mmi_estimation": mmi,
            "raw_uncalibrated_confidence": 0.86,
            "supporting_evidence": ["column shear failure", "infill wall collapse"],
            "structural_vulnerabilities": ["non-ductile reinforced concrete"],
            "building_type": "commercial",
            "building_materials": "reinforced concrete",
            "location_clue_text": None,
            "model_inferred_coordinates": None,
            "scientific_limitations": ["single exterior view"],
            "reasoning": "Consistent with MMI VIII strong shaking indicators.",
        }
        return json.dumps(payload), {
            "calls": 1,
            "prompt_tokens": 1800,
            "candidates_tokens": 260,
            "thoughts_tokens": 350,
            "execution_mode": "live",
        }

    return _invoke


# ══════════════════════════════════════════════════════════════════════════════
# 1. Geolocation 5-Priority Order, PDF Hyperlinks, SSRF, and Optional Geocoding
# ══════════════════════════════════════════════════════════════════════════════


def test_pdf_hyperlink_annotation_extraction_and_priority2_url_pin(tmp_path):
    """PDFs with clickable Google Maps link annotations (no visible coords) resolve via Priority 2."""
    gmaps_uri = (
        "https://www.google.com/maps/place/KBZ+Bank+Pyawbwe/@20.589678,96.052420,17z/"
        "data=!3m1!4b1!4m6!3m5!1s0x0!8m2!3d20.589678!4d96.052420"
    )
    pdf_path = _make_pdf_with_text_and_links(
        tmp_path / "linked_site.pdf",
        "StEER reconnaissance site observation. See Google Maps link for site pin.",
        links=[gmaps_uri],
    )

    extracted = PDFExtractor().extract(pdf_path)
    assert gmaps_uri in extracted.extracted_links

    pipeline = MMIGramPipeline(event=EventConfig.myanmar_2025(), allow_live_api=False)
    prepared = pipeline.prepare_observation(pdf_path)

    assert gmaps_uri in prepared.evidence.extracted_links
    assert prepared.coordinate_provenance == "MAPPING_URL_EMBEDDED"
    assert prepared.coordinates is not None
    assert abs(prepared.coordinates["latitude"] - 20.589678) < 1e-5
    assert abs(prepared.coordinates["longitude"] - 96.052420) < 1e-5
    assert prepared.coordinates["precision_level"] == "url_poi_marker"


def test_geolocation_5_priority_order_and_precision_distinction(tmp_path):
    """Verify strict 5-priority resolution order and site-specific vs approximate separation."""
    # Priority 1 beats Priority 2 URL and never calls geocoding
    adapter = GoogleMapsGeocodingAdapter(allow_live_geocoding=False, cache_path=tmp_path / "cache.json")
    adapter.register_mock_response(
        "Mandalay Palace",
        {
            "formatted_address": "Mandalay Palace, Myanmar",
            "geometry": {"location": {"lat": 21.99, "lng": 96.09}, "location_type": "ROOFTOP"},
        },
    )
    c1, prov1 = resolve_coordinates(
        text="Coordinates: 21.8804, 95.9849 https://www.google.com/maps/?q=20.0001,96.0001",
        region_bounds={"lat_min": 9.0, "lat_max": 29.0, "lon_min": 91.0, "lon_max": 102.0},
        geocoding_adapter=adapter,
    )
    assert prov1 == "DOCUMENT_PARSED"
    assert abs(c1["latitude"] - 21.8804) < 1e-4
    assert adapter.api_call_count == 0

    # Priority 2 approximate viewport center is marked approximate (NOT site-specific)
    c_vp, prov_vp = resolve_coordinates(
        text="Map preview https://www.google.com/maps/@21.9750,96.0833,13z",
        region_bounds={"lat_min": 9.0, "lat_max": 29.0, "lon_min": 91.0, "lon_max": 102.0},
    )
    assert prov_vp == "MAPPING_URL_VIEWPORT_APPROXIMATE"
    assert c_vp["precision_level"] == "approximate_viewport_center"

    # Priority 3 shortened link expansion via mock -> Priority 2 embedded pin
    short_url = "https://maps.app.goo.gl/TestShortPin123"
    expanded = "https://www.google.com/maps/place/Test+Site/data=!3d37.2256!4d37.0143"
    MapURLResolver.register_mock_redirect(short_url, expanded)
    try:
        c3, prov3 = resolve_coordinates(
            text=f"Location link: {short_url}",
            region_bounds={"lat_min": 35.0, "lat_max": 42.0, "lon_min": 26.0, "lon_max": 45.0},
        )
        assert prov3 == "MAPPING_URL_RESOLVED"
        assert c3["precision_level"] == "url_poi_marker"
        assert abs(c3["latitude"] - 37.2256) < 1e-4
    finally:
        MapURLResolver.clear_mock_redirects()

    # Priority 4 mapping-link place name geocoded via optional adapter (ROOFTOP vs APPROXIMATE)
    adapter.register_mock_response(
        "Antakya State Hospital",
        {
            "formatted_address": "Antakya State Hospital, Hatay, Turkey",
            "geometry": {"location": {"lat": 36.2123, "lng": 36.1612}, "location_type": "ROOFTOP"},
        },
    )
    c4_roof, prov4_roof = resolve_coordinates(
        links=["https://www.google.com/maps/place/Antakya+State+Hospital"],
        region_bounds={"lat_min": 35.0, "lat_max": 42.0, "lon_min": 26.0, "lon_max": 45.0},
        geocoding_adapter=adapter,
    )
    assert prov4_roof == "GEOCODED_MAPPING_LINK"
    assert c4_roof["precision_level"] == "geocoded_rooftop"
    assert c4_roof["location_type"] == "ROOFTOP"

    # Approximate / administrative centroid geocoding result is marked non-site-specific
    adapter.register_mock_response(
        "Kahramanmaras Province",
        {
            "formatted_address": "Kahramanmaras, Turkey",
            "geometry": {"location": {"lat": 37.5858, "lng": 36.9371}, "location_type": "APPROXIMATE"},
        },
    )
    c4_approx, prov4_approx = resolve_coordinates(
        links=["https://www.google.com/maps/place/Kahramanmaras+Province"],
        region_bounds={"lat_min": 35.0, "lat_max": 42.0, "lon_min": 26.0, "lon_max": 45.0},
        geocoding_adapter=adapter,
    )
    assert prov4_approx == "GEOCODED_MAPPING_LINK"
    assert c4_approx["precision_level"] == "city_centroid_approximate"

    # Priority 5 unknown location remains None (never fabricated)
    c5, prov5 = resolve_coordinates(text="General seismic reconnaissance overview without location.")
    assert c5 is None
    assert prov5 == "UNKNOWN"


def test_geocoding_offline_guard_ssrf_and_disk_cache(tmp_path):
    """Geocoding is disabled by default, caches repeat lookups, and SSRF blocks unsafe hosts."""
    cache_file = tmp_path / "geocode_cache.json"

    # Offline by default: zero live requests
    offline_adapter = GoogleMapsGeocodingAdapter(allow_live_geocoding=False, cache_path=cache_file)
    assert offline_adapter.geocode("Mandalay University") is None
    assert offline_adapter.api_call_count == 0
    assert offline_adapter.offline_blocked_count == 1

    # Custom fetcher populates disk cache; repeat lookup hits cache with zero extra calls
    calls = []

    def fake_fetcher(params):
        calls.append(params["address"])
        return {
            "formatted_address": "Sagaing Bridge, Myanmar",
            "geometry": {"location": {"lat": 21.8788, "lng": 95.9849}, "location_type": "RANGE_INTERPOLATED"},
        }

    adapter1 = GoogleMapsGeocodingAdapter(
        allow_live_geocoding=False,
        cache_path=cache_file,
        custom_fetcher=fake_fetcher,
    )
    r1 = adapter1.geocode("Sagaing Bridge, Myanmar")
    assert r1 is not None and r1.precision_level == "geocoded_interpolated" and not r1.from_cache
    assert len(calls) == 1

    # Fresh adapter reads persisted disk cache with zero fetcher calls
    adapter2 = GoogleMapsGeocodingAdapter(allow_live_geocoding=False, cache_path=cache_file)
    r2 = adapter2.geocode("  sagaing bridge, myanmar ")
    assert r2 is not None and r2.from_cache is True
    assert adapter2.cache_hit_count == 1
    assert adapter2.api_call_count == 0

    # SSRF host & IP guard
    assert MapURLResolver.is_safe_redirect_host("localhost") is False
    assert MapURLResolver.is_safe_redirect_host("127.0.0.1") is False
    assert MapURLResolver.is_safe_redirect_host("169.254.169.254") is False
    assert MapURLResolver.is_safe_redirect_host("internal.local") is False
    assert MapURLResolver.is_safe_redirect_host("evil.example.com") is False
    assert MapURLResolver.is_private_or_reserved_ip("169.254.169.254") is True
    assert MapURLResolver.is_private_or_reserved_ip("10.0.0.5") is True
    assert MapURLResolver.resolve_shortened_url("https://maps.app.goo.gl/abc", allow_network=False) is None

    # CLI requires explicit double confirmation for paid geocoding
    pdf_path = _make_pdf_with_text_and_links(tmp_path / "p.pdf", "Building damage inspection report.")
    rc = cli_main(["analyze", str(pdf_path), "--enable-geocoding"])
    assert rc == 2


def test_stage3_accepts_geocoded_rooftop_and_flags_approximate_centroid(tmp_path):
    """Stage 3 treats geocoded_rooftop as site-specific export candidate and flags approximate centroids."""
    pdf_rooftop = _make_pdf_with_text_and_links(
        tmp_path / "rooftop.pdf",
        "Severe exterior column damage documented in field survey.",
        links=["https://www.google.com/maps/place/Antakya+Clinic"],
    )
    pdf_approx = _make_pdf_with_text_and_links(
        tmp_path / "approx.pdf",
        "Severe exterior column damage documented in field survey.",
        links=["https://www.google.com/maps/place/Hatay+Province"],
    )

    adapter = GoogleMapsGeocodingAdapter(allow_live_geocoding=False, cache_path=None)
    adapter.register_mock_response(
        "Antakya Clinic",
        {
            "formatted_address": "Antakya Clinic, Hatay, Turkey",
            "geometry": {"location": {"lat": 37.20, "lng": 37.05}, "location_type": "ROOFTOP"},
        },
    )
    adapter.register_mock_response(
        "Hatay Province",
        {
            "formatted_address": "Hatay, Turkey",
            "geometry": {"location": {"lat": 37.20, "lng": 37.05}, "location_type": "APPROXIMATE"},
        },
    )

    turkey_event = EventConfig(
        event_id="us6000jllz",
        origin_time_utc="2023-02-06T01:17:34Z",
        region_bounds={"lat_min": 35.0, "lat_max": 42.0, "lon_min": 26.0, "lon_max": 45.0},
        epicenter=(37.2256, 37.0143, 10.0),
        rupture_geojson=_turkey_mock_rupture(),
    )
    pipeline = MMIGramPipeline(
        event=turkey_event,
        allow_live_api=False,
        custom_invoker=_mock_live_assessment_invoker(mmi=8.1),
        geocoding_adapter=adapter,
    )

    rec_roof = pipeline.process(pdf_rooftop)
    rec_approx = pipeline.process(pdf_approx)

    assert rec_roof.status == "ESTIMATED"
    assert rec_roof.export_eligible is True
    assert rec_roof.geographic_resolution["has_exportable_site_coordinates"] is True
    assert rec_roof.geographic_resolution["precision_level"] == "geocoded_rooftop"
    assert rec_roof.geographic_resolution["rrup_km"] is not None

    assert rec_approx.status == "REVIEW_REQUIRED"
    assert rec_approx.export_eligible is False
    assert "APPROXIMATE_COORDINATES" in rec_approx.flags
    assert rec_approx.geographic_resolution["has_exportable_site_coordinates"] is False


# ══════════════════════════════════════════════════════════════════════════════
# 2. Event-Independent USGS Product Retrieval & CLI Workflow
# ══════════════════════════════════════════════════════════════════════════════


def test_usgs_fetch_cli_and_event_config_for_non_myanmar_event(tmp_path):
    """Fetch/cache USGS products for a non-Myanmar event via mocked HTTP, then run offline CLI."""
    cache_root = tmp_path / "events"

    # 1. Offline uncached fetch-usgs fails cleanly without network
    rc_offline = cli_main(["fetch-usgs", "us6000jllz", "--cache-dir", str(cache_root)])
    assert rc_offline == 1

    # 2. Authorized --allow-network fetch-usgs with mocked urlopen caches all standard products
    url_payloads = {
        "https://earthquake.usgs.gov/fdsnws/event/1/query?eventid=us6000jllz&format=geojson": json.dumps(
            _turkey_mock_event_summary()
        ).encode("utf-8"),
        "https://earthquake.usgs.gov/mock/rupture.json": json.dumps(_turkey_mock_rupture()).encode("utf-8"),
        "https://earthquake.usgs.gov/mock/stationlist.json": json.dumps(_turkey_mock_stationlist()).encode("utf-8"),
        "https://earthquake.usgs.gov/mock/attenuation_curves.json": json.dumps(_turkey_mock_attenuation()).encode(
            "utf-8"
        ),
        "https://earthquake.usgs.gov/mock/info.json": json.dumps({"input": {"event_information": {}}}).encode("utf-8"),
        "https://earthquake.usgs.gov/mock/grid.xml": b"<shakemap_grid></shakemap_grid>",
    }

    class _MockResp:
        def __init__(self, body: bytes):
            self._body = body

        def read(self) -> bytes:
            return self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=15.0):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        assert url in url_payloads, f"Unexpected URL requested: {url}"
        return _MockResp(url_payloads[url])

    with patch("urllib.request.urlopen", side_effect=_fake_urlopen):
        rc_live = cli_main(
            ["fetch-usgs", "us6000jllz", "--cache-dir", str(cache_root), "--allow-network"]
        )
    assert rc_live == 0

    usgs_dir = cache_root / "us6000jllz" / "usgs"
    for fname in ("event_summary.json", "rupture.json", "stationlist.json", "attenuation_curves.json", "manifest.json"):
        assert (usgs_dir / fname).exists()

    # 3. Subsequent offline fetch-usgs and EventConfig.from_usgs succeed with zero network
    rc_cached = cli_main(["fetch-usgs", "us6000jllz", "--cache-dir", str(cache_root)])
    assert rc_cached == 0

    cfg = EventConfig.from_usgs("us6000jllz", cache_dir=cache_root, allow_live_download=False)
    assert cfg.event_id == "us6000jllz"
    assert cfg.origin_time_utc is not None and cfg.origin_time_utc.startswith("2023-02-06")
    assert cfg.epicenter is not None and abs(cfg.epicenter[0] - 37.2256) < 1e-4
    assert cfg.region_bounds is not None and 37.2256 > cfg.region_bounds["lat_min"]
    assert cfg.rupture_path == usgs_dir / "rupture.json"

    # 4. Local user-supplied rupture file overrides cached rupture cleanly
    custom_rup = tmp_path / "custom_rupture.json"
    custom_rup.write_text(json.dumps(_turkey_mock_rupture()), encoding="utf-8")
    cfg_override = EventConfig.from_usgs(
        "us6000jllz",
        cache_dir=cache_root,
        allow_live_download=False,
        rupture_path=custom_rup,
    )
    assert cfg_override.rupture_path == custom_rup

    # 5. Offline CLI analyze with --event-id auto-hydrates Turkey event metadata & rupture (no Myanmar hardcoding!)
    obs_pdf = _make_pdf_with_text_and_links(
        tmp_path / "turkey_site.pdf",
        "Coordinates: 37.2500, 37.1000\nHeavy shaking damage to commercial concrete frame.",
    )
    out_json = tmp_path / "turkey_obs.json"
    rc_an = cli_main(
        [
            "analyze",
            str(obs_pdf),
            "--event-id",
            "us6000jllz",
            "--usgs-cache-dir",
            str(cache_root),
            "--output",
            str(out_json),
        ]
    )
    assert rc_an == 0
    saved = json.loads(out_json.read_text(encoding="utf-8"))
    assert saved["event_id"] == "us6000jllz"
    assert saved["geographic_resolution"]["rrup_km"] is not None
    assert saved["distances"]["has_finite_fault"] is True


# ══════════════════════════════════════════════════════════════════════════════
# 3. Canonical ObservationRecord -> MMIRrupPlotter & ShakeMapExporter Verification
# ══════════════════════════════════════════════════════════════════════════════


def test_canonical_observations_plot_mmi_rrup_and_export_shakemap(tmp_path):
    """Canonical ObservationRecords plot cleanly via MMIRrupPlotter and export to agent_mmi_dat.json."""
    cache_root = tmp_path / "events"
    provider = USGSProductProvider(cache_dir=cache_root, allow_live_download=False)
    provider.save_product("us6000jllz", "event_summary.json", _turkey_mock_event_summary())
    provider.save_product("us6000jllz", "rupture.json", _turkey_mock_rupture())
    provider.save_product("us6000jllz", "stationlist.json", _turkey_mock_stationlist())
    provider.save_product("us6000jllz", "attenuation_curves.json", _turkey_mock_attenuation())

    cfg = EventConfig.from_usgs("us6000jllz", cache_dir=cache_root, allow_live_download=False)
    pipeline = MMIGramPipeline(
        event=cfg,
        allow_live_api=False,
        custom_invoker=_mock_live_assessment_invoker(mmi=8.2),
    )

    pdf1 = _make_pdf_with_text_and_links(
        tmp_path / "site_a.pdf",
        "Coordinates: 37.2400, 37.1100\nReinforced concrete shear wall cracks observed.",
    )
    rec = pipeline.process(pdf1)
    rec_dict = rec.to_dict()
    rec_dict["provenance"]["execution_mode"] = "live"
    rec_dict["model_identifier"] = "gemini-3.8-flash"

    # 1. Verify MMIRrupPlotter directly on canonical ObservationRecord (non-Myanmar event)
    plot_dir = tmp_path / "plots"
    plotter = MMIRrupPlotter(event_id="us6000jllz", output_dir=plot_dir)
    assert "Myanmar" not in plotter.event_name

    obs_file = tmp_path / "canonical_obs.json"
    obs_file.write_text(json.dumps([rec_dict], indent=2), encoding="utf-8")

    rc_plot = cli_main(
        [
            "plot-mmi-rrup",
            "--input",
            str(obs_file),
            "--output-dir",
            str(plot_dir),
            "--event-id",
            "us6000jllz",
            "--usgs-cache-dir",
            str(cache_root),
        ]
    )
    assert rc_plot == 0
    for ext in ("pdf", "png", "csv", "json"):
        assert (plot_dir / f"mmi_vs_rrup.{ext}").exists()

    backing = json.loads((plot_dir / "mmi_vs_rrup.json").read_text(encoding="utf-8"))
    assert backing["event_id"] == "us6000jllz"
    assert "Pazarcik" in backing["event_name"]
    assert backing["counts"]["accepted_qualified"] == 1
    assert backing["counts"]["usgs_dyfi_stations"] == 2
    assert backing["observations"][0]["relevance_decision"] == "ESTIMABLE"

    # 2. Verify canonical ShakeMapExporter -> agent_mmi_dat.json with expert approval + duplicate SHA-256 check
    queue = HumanReviewQueue(tmp_path / "review_queue.json")
    queue.check_and_enqueue(item_id=rec_dict["observation_id"], state=rec_dict, force=True)
    queue.approve(rec_dict["observation_id"], reviewer_id="clara_yoon", notes="Verified site damage")

    export_dir = tmp_path / "shakemap_out"
    exporter = ShakeMapExporter(event_id="us6000jllz", default_stddev=0.50, output_dir=export_dir)
    # Include a duplicate copy with same sha256 to verify canonical SHA-256 dedupe works
    stats = exporter.export_observations(
        observations=[rec_dict, dict(rec_dict, file_name="site_a_copy.pdf")],
        require_expert_approval=True,
        review_queue=queue,
    )
    assert stats["exported_count"] == 1
    assert stats["excluded_count"] == 1

    geojson = json.loads((export_dir / "agent_mmi_dat.json").read_text(encoding="utf-8"))
    assert geojson["type"] == "FeatureCollection"
    assert len(geojson["features"]) == 1
    feat = geojson["features"][0]
    assert abs(feat["geometry"]["coordinates"][0] - 37.1100) < 1e-4  # GeoJSON [lon, lat]
    assert abs(feat["geometry"]["coordinates"][1] - 37.2400) < 1e-4
    assert feat["properties"]["intensity"] == 8.2
    assert feat["properties"]["nresp"] is None
