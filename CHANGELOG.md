# Changelog
## 3.4 (2026-12-15)
* Nine independently selectable AI models: vehicle detection (YOLO11n/s/m), plate detection (YOLOv9-tiny, YOLO11s/m) and OCR (PP-OCRv5 Mobile, FastPlateOCR CCT-XS/CCT-S v2 Global), with an AI Engine settings card (Save / Apply / Test), database persistence, and CUDA → DirectML → CPU fallback (`UGV_DEVICE=cpu` forces CPU). `download_models.py --all` fetches the additional models.
* UI fixes: liquid cursor trail and card glow removed; display settings popup no longer opens behind page cards and scrolls when tall.
* Event pipeline bug fixes: tracking state resets on source restart (no false ENTRY/EXIT after camera switch), only currently visible vehicles are processed, tracker missed-count corrected, duplicate protection starts only after a successful database save, a plate read is attempted on the crossing frame for fast vehicles, a saved model that fails to load falls back to Light, and empty CCT OCR results now report zero confidence.
* Tests: 102 passed (97 existing + 5 new pipeline-worker tests).
* Known limitations: YOLO11s/m plate models and PP-OCRv5 Mobile were not tested with real weights (download hosts blocked in the test environment); end-to-end plate reading did not succeed on the synthetic test video (events recorded as UNCLEAR) — real gate footage testing is still required; GPU execution, live camera input and the full browser UI were not tested; a vehicle stopped exactly on the gate line may trigger a false event; a second vehicle following very closely may be missed.
* Licensing note: Ultralytics YOLO11 and MorseTechLab plate weights are AGPL-3.0 — review before deployment or distribution.
## 3.3 (2026-12-14)
* Debugged build: entry/exit mismatch alerts, stay-time and retention-purge fixes, new state tests.
## 2.0
* Built to the NPRS SRS v1.2: Guard/Admin roles, owner records with several vehicles, event pictures, corrections, guard decisions, search, daily/monthly reports, audit trail with old/new values, retention, demo data.
* New white liquid interface (light/dark), cursor effects, per-click sounds, offline fonts.
* CPU-only pipeline: YOLO11n + YOLOv9-tiny plate detector + PP-OCRv5 mobile (all ONNX Runtime).
* Kaggle/Colab notebook; 89 API tests, browser tests, real-model pipeline check.
* 29 bugs/weaknesses of the previous version fixed (see `docs/CHANGES_AND_DECISIONS.md`).
* Test-video option kept for now; **it will be removed in the next version.**
