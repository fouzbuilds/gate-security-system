# Changelog
## 3.3 (2026-12-14)
* **Debugged release** (Testing and Debugging Report, 5 December 2026): entry/exit mismatch alerts — a repeated ENTRY for a vehicle already inside, or an EXIT with no prior ENTRY, is recorded but flagged with an "Entry/Exit Mismatch" alert for the guard.
* Stay time is counted from the first entry of a stay (a repeated ENTRY no longer overwrites it), and the retention purge leaves no phantom "inside" vehicles.
* New tests `tests/test_events_state.py` cover the mismatch alerts, stay-time consistency and the purge fix.
* Ownership: MIT `LICENSE` and `NOTICE` name Muhammad Ahmar as author and copyright holder; source files carry a copyright header.
## Previous release
* Built to the NPRS SRS v1.2: Guard/Admin roles, owner records with several vehicles, event pictures, corrections, guard decisions, search, daily/monthly reports, audit trail with old/new values, retention, demo data.
* New white liquid interface (light/dark), cursor effects, per-click sounds, offline fonts.
* CPU-only pipeline: YOLO11n + YOLOv9-tiny plate detector + PP-OCRv5 mobile (all ONNX Runtime).
* Kaggle/Colab notebook; 89 API tests, browser tests, real-model pipeline check.
* 29 bugs/weaknesses of the previous version fixed (see `docs/CHANGES_AND_DECISIONS.md`).
* Test-video option kept for now; **it will be removed in the next version.**
