# Concise Numerical Results Summary (Corrected for EPS 55 Presentation)

| Section | Metric | Value | Notes & Provenance |
| :--- | :--- | :--- | :--- |
| Dataset Scope & Cost | Source StEER PDFs processed | **222 / 222 (0 failed)** | Completed live run (5 pilot + 217 new); Gemini 3.8 Flash HIGH |
| Dataset Scope & Cost | API calls & billed tokens | **234 calls | 749,103 tokens** | 329,010 prompt; 141,498 candidate; 278,595 thinking |
| Dataset Scope & Cost | Total live API cost | **$1.82211 USD** | 7.29% of $25.00 budget ceiling (Standard Paid Tier) |
| Dataset Scope & Cost | MMI reference definitions | **10 local USGS defs (I-X)** | Versioned local asset (usgs_10level_v1, full_scale) |
| Screening & Duplicates | Estimable documents | **117 (52.7%)** | Assigned numeric uncalibrated MMI via multimodal CRAG |
| Screening & Duplicates | Review-required (keyword-deferred) | **85 (38.3%)** | Conservative local text triage; NOT confirmed false-positive elimination |
| Screening & Duplicates | Review-required (ground-failure only) | **16 (7.2%)** | Surface fault/liquefaction text without structural shaking keywords |
| Screening & Duplicates | Not estimable (screened out) | **4 (1.8%)** | Regional overview maps / non-reconnaissance slides ($0.00 API cost) |
| Screening & Duplicates | Near-duplicates (original vs corrected) | **219 -> 6** | Original bug hashed shared StEER header logo Im0; corrected excludes logos |
| MMI & Spatial Metrics | Numeric MMI summary (n=117) | **Mean 8.39, Median 8.50, SD 0.79** | Range [5.0, 10.0]; uncalibrated model confidence only |
| MMI & Spatial Metrics | Geolocated records (all / w/ MMI) | **136 all / 87 w/ MMI** | Includes 109 exact DD, 24 exact DMS, 3 township centroids |
| MMI & Spatial Metrics | Proximal Rrup <= 5 km (numeric MMI) | **44 / 87 (50.6%)** | All geolocated w/ Rrup <= 5 km: 44 / 87 |
| MMI & Spatial Metrics | Surface faulting flagged | **8 observations** | Physics Critic delineated fault slip from vibratory shaking |
| MMI & Spatial Metrics | Preliminary ShakeMap candidates vs exports | **85 candidates -> 0 exported** | 85 have numeric MMI + site coords; ShakeMap exporter exports 0 pending review |
| Preliminary Clara Comparison | Co-evaluated overlap (page-num match) | **183 overlaps (117 co-eval, 66 deferred)** | Preliminary filename/page matching; page-092 in Clara only, page-223 in source only |
| Preliminary Clara Comparison | Agreement within +-0.5 MMI | **113 / 117 (96.6%)** | r = 0.886, MAE = 0.268, Mean Diff = -0.074 |
| P-02 Sensitivity Exp. | Pyawbwe KBZ Bank (page-76) | **38.005 km from nearest DYFI** | Rrup = 1.268 km; Reconstructed baseline at site = 9.95 MMI |
| P-02 Sensitivity Exp. | Single-point conditioning (sigma=0.50, nresp=null) | **-1.13 (8.0), -0.84 (8.5), -0.55 (9.0)** | Event bias shifts -0.058, -0.043, -0.029 MMI across 36->37 bias stations |
