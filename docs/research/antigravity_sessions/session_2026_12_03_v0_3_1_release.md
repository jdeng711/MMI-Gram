# Antigravity Session Record: MMI-Gram v0.3.1 Release

## 1. Session Metadata
- **Date:** December 3, 2026
- **Researcher:** Jason Deng (Harvard EPS 55)
- **Merged Release Commit on `main`:** `f6d4bc8ba19b3720c7b96e281aed974246ee6c2d` (`f6d4bc8`)
- **Annotated Release Tag:** `v0.3.1` (pointing to `f6d4bc8`, pushed to `origin`)
- **Preserved Prior Release Tag:** `v0.3.0` (intact at `a1d48fec9b5b83bd44eb3f2f45df6a9b15e655ec`)
- **Source Branch Merged:** `fix/phase1-requirements-alignment` (`fdb269c`, building on approved `6c0104d`) via non-fast-forward merge (`git merge --no-ff`)
- **Paid API Calls Executed:** `0` (\$0.00)
- **PyPI / Registry Publication:** None
- **Phase II Artifacts Preserved Outside Release:** `phase2_social_ingestion_feasibility.md` (conversation artifact) and `docs/research/antigravity_sessions/session_2026_12_03_phase2_social_ingestion_feasibility.md` (left untracked for the upcoming Phase II branch)

---

## 2. Exact Archived User Prompt

> I approve the Phase I requirements-alignment maintenance changes at commit `6c0104d` on `fix/phase1-requirements-alignment`.
>
> Proceed with the focused v0.3.1 release.
>
> 1. Update the package version consistently to 0.3.1.
> 2. Prepare concise release notes documenting the restoration of optional Google Maps geocoding, PDF hyperlink extraction, event-independent USGS product retrieval, canonical MMI versus Rrup plotting, and exporter compatibility.
> 3. Perform a final offline regression test and fresh-wheel installation check.
> 4. Verify that geocoding and URL expansion remain explicitly authorized, that approximate locations are not treated as verified observation sites, and that arbitrary-event USGS retrieval does not silently substitute Myanmar metadata.
> 5. Preserve all historical research artifacts and the v0.3.0 tag.
> 6. Merge the maintenance branch into main through the normal repository process.
> 7. Create and push an annotated v0.3.1 tag.
> 8. Archive this prompt and your response.
>
> Do not undertake further architectural changes, modify the canonical inference prompt, execute paid API requests, rerun historical experiments, or initiate social media collection.
>
> Preserve the separate Phase II feasibility report and session archive for the upcoming Phase II branch.
>
> Report the final release commit, tag, test results, and any genuine blockers.
>
> MMI-Gram v0.3.1 will serve as our Phase I baseline going forward.

---

## 3. Release Verification Summary

1. **Consistent Version Update & Release Notes:**
   - Updated package version to `0.3.1` across `pyproject.toml`, `src/mmigram/__init__.py`, `src/mmigram/comparison/comparator.py`, and `docs/architecture.md`, and added `docs/release_v0.3.1.md` linked from `README.md` (commit `fdb269c` on `fix/phase1-requirements-alignment`).
2. **Offline Regression Suite, Fresh-Wheel Build & Runtime Invariant Verification:**
   - Pre-merge offline test suite: **`126 passed in 3.12s`** (0 failures, 0 errors, 0 skips).
   - Built fresh wheel `mmigram-0.3.1-py3-none-any.whl` (`144,197` bytes, SHA-256 `47dfd3b1321eb9bd054fc1dec1aaf8b2bb4d144a7543fe10257373af1610e9b5`) and installed into an isolated `/tmp/mmigram_v031_venv` virtual environment.
   - Verified directly against the installed wheel package (`mmigram.__version__ == "0.3.1"`):
     - `GoogleMapsGeocodingAdapter` defaults strictly to `allow_live_geocoding=False` (`offline_blocked_count == 1`) and `MapURLResolver.resolve_shortened_url(..., allow_network=False)` performs zero network requests.
     - `approximate_viewport_center`, `geocoded_geometric_center`, `city_centroid_approximate`, `model_visual_guess`, and `unknown` are all excluded from `SITE_SPECIFIC_PRECISIONS`.
     - `EventConfig.from_usgs("us6000nonexistent", ..., allow_live_download=False)` preserves `origin_time_utc=None`, `epicenter=None`, `region_bounds=None`, and `rupture_path=None` (never substituting Myanmar metadata).
     - `mmigram check-config` from the installed wheel verified `usgs_10level_v1` complete (1–10) and `gemini-3.8-flash (thinking=HIGH)`.
3. **Merge, Tagging, Push & Historical Artifact Integrity:**
   - Merged `fix/phase1-requirements-alignment` into `main` via `git merge --no-ff` -> commit `f6d4bc8ba19b3720c7b96e281aed974246ee6c2d`.
   - Created annotated tag `v0.3.1` on `f6d4bc8`; verified `v0.3.0` tag remains unchanged at `a1d48fec9b5b83bd44eb3f2f45df6a9b15e655ec`.
   - Post-merge offline regression suite on `main`: **`126 passed in 3.23s`**.
   - Historical artifact integrity check: `git diff --stat v0.3.0 -- data/ presentation_assets/` returned empty (0 files modified).
   - Pushed `main`, `fix/phase1-requirements-alignment`, and `v0.3.1` to `origin` (`https://github.com/jdeng711/MMI-Gram/releases/tag/v0.3.1`).
4. **Blockers:**
   - None for the Git release and tag. As with `v0.3.0`, `gh` CLI is not installed locally, so if you want a GitHub Release UI entry for `v0.3.1`, publish it via `https://github.com/jdeng711/MMI-Gram/releases/new?tag=v0.3.1` using `docs/release_v0.3.1.md`.
