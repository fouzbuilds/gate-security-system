# SRS traceability — NPRS v1.2 → this software

How every requirement of the *Number Plate Recognition System (NPRS) – University Security Gate* SRS is met, where in
the code, and which automatic test proves it. “Browser test” = `tests/ui/t_interact.mjs`, “Pipeline check” =
`tests/run_pipeline_check.py`, everything else is in `tests/test_*.py` (run `python -m pytest tests`).

| Req. | What the SRS asks | How it is done (where) | Proof |
|---|---|---|---|
| FR-01 | Capture a vehicle image automatically | Picture of the vehicle + plate saved when it crosses the gate line (`main.save_event_images`) | test_events (AT-01), Pipeline check |
| FR-02 | Find the plate in the image | YOLOv9-tiny plate detector inside the vehicle crop (`ai_models.OnnxPlateDetector`, `detector.extract_plate`) | Pipeline check |
| FR-03 | Read the characters | PP-OCRv5 English mobile recognition model (`ocr_engine.py`) | test_ocr.py, Pipeline check |
| FR-04 | Show recognised plate to the guard | Live gate screen, plate chip + verdict | Browser test |
| FR-05 | Pakistani plate formats (Punjab, Sindh, KPK, Balochistan, ICT) | `plates.py`: `LEA-4521`, `ABC-123`, `A-123`, `LEA-21-1234`; look-alike repair; province is an optional field | test_records (AT-13) |
| FR-06 | Unreadable → warning + manual check | status `UNCLEAR`, amber verdict, alert “Plate Unclear”, never a match | test_events (AT-05) |
| FR-07 | Guard corrects plate text | `POST /api/events/{id}/correct` (re-matches, updates alert + inside list, audit old/new) | test_events (AT-06), Browser test |
| FR-08 | Cars, motorcycles, buses/vans | YOLO11n classes car, motorcycle → Bike, bus/truck → Van | detector code; *bike path not yet run on real footage* |
| FR-09 | Guard corrects vehicle type | same correction route / dialog | test_events |
| FR-10–12 | Match against approved records; show owner details | `database.find_vehicle`, owner block on the live screen | test_events (AT-03) |
| FR-13–15, FR-25 | Unknown alert, saved for review, never auto-allowed; save image, plate, time | status `UNKNOWN`, alert queue, no approve route exists | test_events (AT-04, AT-15) |
| FR-16–19 | Save image, plate, date/time, entry/exit as two event types, automatic time | `events` table: `direction`, `status`, pictures, `ts` | test_events (AT-07) |
| FR-20–24, FR-33, FR-38 | Owner records, several vehicles, make/model/colour/province, add/update/deactivate/delete | Owners & vehicles screen, `/api/faculty*`, `/api/vehicles*` | test_records (AT-08, AT-12) |
| FR-21 | Designation, contact, photo | optional fields; photo upload re-encoded and size-limited; guards never see contact numbers | test_records |
| FR-26, FR-27 | Search by full/partial plate, name, employee ID, department | `/api/search`, Search screen | test_records (AT-09) |
| FR-28–30 | Daily and monthly reports with totals | Reports screen, JSON + CSV + print/PDF, time-zone aware days | test_reports_settings (AT-10) |
| FR-31, FR-32 | Individual login, Guard and Administrator roles, role-specific screens | `auth.py`, role-based navigation, server-side checks | test_auth (AT-11), Browser test |
| FR-34, FR-35 | User management, audit of changes (who, what, when, old/new) | Users and Audit screens, `audit_log` with old/new values | test_auth, test_records |
| FR-36, NFR-12 | Retention settings approved by the university | Settings → Retention (0 = keep); pictures and records separately | test_reports_settings |
| FR-37, FR-39 | 10–20 fictional demo records; remove before live use | Settings → Demo data (14 vehicles); one-click removal incl. test-video events | test_zz_backup_demo (AT-14) |
| FR-40, NFR-14 | Guard makes the final decision; no gate control | Allow / Refer / Refuse are only recorded; no route opens a gate | test_events (AT-15) |
| NFR-01 | Result quickly enough | recognition time stored per event (ms); the target must still be agreed (OI-02) | Pipeline check prints it |
| NFR-02 | Reliable reading | depends on camera and lighting; **not guaranteed** (SRS 1.5) — see README “Accuracy” | — |
| NFR-03–05 | Accounts only, server-enforced roles, pictures only for authorised users | every `/api` route needs a session; admin routes checked on the server; pictures behind login | test_auth |
| NFR-06 | Never lose confirmed events; DB failure is reported, never “saved” falsely | WAL database, 503 “Nothing was saved”, red banner on the guard screen | test_auth |
| 4.3 iv | Camera failure shown; old image never a new event | camera status banner; placeholder pictures are never processed | test_reports_settings, Pipeline check |
| NFR-08 | Clear guard screen; entry/exit separated | verdict box + separate Entries / Exits columns | Browser test |
| NFR-09 | Corrections traceable | audit trail + “corrected” flag + original plate kept | test_events |
| NFR-10, 11 | Maintainable, scalable | plain Python/SQLite/vanilla JS, no build step; indexes | — |
| NFR-13 | Operating system / browser documented | README | — |
| 6.3 | Data privacy | contact numbers admin-only, hashed passwords, no secrets in backups/audit | test_records, test_reports_settings |
| OI-01…12 | Open decisions | see `docs/CHANGES_AND_DECISIONS.md` (each has a safe configurable default) | — |
