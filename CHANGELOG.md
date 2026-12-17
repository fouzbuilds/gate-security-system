# Changelog
## 3.6 (2026-12-16)
* Heavy accuracy update by Fouz Khan (@fouzbuilds), merged from PR #2 — new `heavy-update/` folder, nothing existing overwritten: multi-frame voting + best-frame selection (`code/plate_voting.py`), plate crop enhancement before OCR (`code/plate_enhance.py`), Pakistani plate format correction + fuzzy database match (`code/plate_format.py`), plus the Ultra tier plan and low-confidence guard warning (`docs/UPDATE_PLAN.md`). The modules are ready to wire into the tracker/OCR pipeline; the Settings Light/Medium/Heavy model selection (27 combinations) is unchanged.
## 3.5 (2026-12-15)
* Frontend look restored from v3.2: University of Layyah logo landing/front page, liquid-glass login page, UL branding on landing/auth/app shell and the "Built by Muhammad Ahmar" footer. The v3.4 pipeline-fixed zip had brought back an older UI; that is fixed.
* Backend and AI pipeline unchanged from v3.4 (9 selectable AI models — vehicle/plate/OCR x Light/Medium/Heavy — and the pipeline fixes). The restored frontend is wired to the v3.4 APIs, including the AI model selection (Save / Apply / Test) in Settings.
* Google sign-in, e-mail invitations and e-mail password reset are not part of the v3.4 backend, so those buttons now show a clear "not set up on this server" message instead of failing; username/password sign-in and "Create with password" work as before.
* The liquid cursor trail / card-glow mouse animation stays removed (as in v3.4) and the Display & sound popover layout fix (opens above page cards, scrolls when tall) is preserved.
* MIT LICENSE, NOTICE and copyright headers kept/restored.
## 3.4 (2026-12-15)
* Pipeline fixes and 9 selectable AI models (vehicle/plate/OCR x Light/Medium/Heavy) with a Settings model picker.
## 3.3 (2026-12-14)
* Debugged build relabelled 3.3; MIT LICENSE/NOTICE preserved.
## 2.0
* Built to the NPRS SRS v1.2: Guard/Admin roles, owner records with several vehicles, event pictures, corrections, guard decisions, search, daily/monthly reports, audit trail with old/new values, retention, demo data.
* New white liquid interface (light/dark), cursor effects, per-click sounds, offline fonts.
* CPU-only pipeline: YOLO11n + YOLOv9-tiny plate detector + PP-OCRv5 mobile (all ONNX Runtime).
* Kaggle/Colab notebook; 89 API tests, browser tests, real-model pipeline check.
* 29 bugs/weaknesses of the previous version fixed (see `docs/CHANGES_AND_DECISIONS.md`).
* Test-video option kept for now; **it will be removed in the next version.**
