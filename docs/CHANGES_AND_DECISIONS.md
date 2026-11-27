# What changed in version 2.0, and why

## 1. How the SRS was used
The SRS (NPRS v1.2) is the requirements baseline. Where it was silent, vague or conflicted with how a real gate works,
a sensible choice was made and is listed here so the client can confirm or change it. Nothing in the SRS was left out.

## 2. Open issues (OI-xx): what the software does until the client decides
| OI | Question | What v2.0 does for now |
|---|---|---|
| 01 | Accuracy target | none promised; confidence is stored for every read; unclear reads go to a person |
| 02 | Response time | recognition time (ms) is saved with each event so a target can be measured |
| 03 | Camera / position | RTSP/HTTP link in Settings; advice in README (plate ≥ 100–150 px wide at the line) |
| 05 | Retention | **keep everything** until an administrator sets days (records and pictures separately) |
| 07 | Unknown-vehicle approval | alert queue with Active → Investigating → Acknowledged → Cleared + notes; the guard records Allow / Refer / Refuse |
| 08 | Can guards correct records? | setting “Guards may correct…” (default **on**); every correction is audited |
| 09 | Database / backup | SQLite (one file, WAL); Backup & restore in Settings; copy the `data/` folder for pictures |
| 10 | Report formats | on screen, **CSV (Excel)**, and **Print / Save as PDF** from the browser |
| 11 | Language | English screens and manual; the structure allows adding Urdu later |
| 04, 06, 12 | Hours, photos/phones, SRS approval | photos and contact numbers are optional and admin-only; not a software matter |

## 3. Things added or interpreted beyond the SRS
* **Guard decision** (Allow / Refer / Refuse) recorded with name and time — supports FR-40 and UC-04. It never controls a gate.
* **Event pictures** for every event, not only alerts (FR-16, FR-25), with a plate crop beside the vehicle picture.
* **Test-video mode** is kept for this version (requested) but every event from it is tagged *test video / demo* and one button removes them (AT-14). It will be removed in the next version.
* **University Authority** has no login (SRS table: login N/A); it decides outside the system.
* **Deactivated** records are not approved vehicles: they show as *unknown* with a note.
* Province is stored when known but **never** decides entry (SRS 3.3).

## 4. Bugs and weaknesses found in the previous version and fixed
1. Entry/exit was decided by *toggling*, ignoring the real direction of travel → now the crossing direction is used.
2. Unknown/unreadable vehicles had no entry/exit direction and no picture (only alerts had a frame) → every event has both.
3. Role “Operator” → **Guard** (SRS wording); existing databases are upgraded automatically after a safety copy.
4. “Today” used the server’s own clock (wrong by 5 h on Kaggle/Colab, which run in UTC) → one configured time zone (default Asia/Karachi).
5. Entry/exit history was **deleted after 7 days by default**, which breaks monthly reports → default is keep forever.
6. Wide-open CORS together with login cookies → removed; CSRF header, SameSite cookies, security headers and a strict content-security policy added.
7. A disabled user or changed role only took effect when the session expired; sessions were lost on restart → sessions live in the database (hashed) and are ended instantly.
8. “Choose a new password” was enforced only by the web page → enforced on the server too; other sessions end after a password change.
9. No login lock-out, 6-character passwords → lock-out after 5 failures; 8+ characters with a letter and a digit; weak list.
10. Saving settings with an empty mail-password box wiped the saved password → empty means “keep”; the secret is never returned, never in backups or the audit log.
11. Restore trusted column names from the file (SQL injection), was not all-or-nothing, could lock everybody out → validated, atomic, refuses a backup without an Admin; old (v1) backups are upgraded.
12. Test-video upload loaded the whole file into memory with no limit/type check → streamed, size-limited, checked; uploading again deletes the old copy.
13. CSV cells beginning with `= + - @` could run as formulas in Excel → neutralised.
14. Searching `_` or `%` matched everything → wildcards are literal.
15. Possible stored script injection through owner names in the old screens → all screens build text safely (never `innerHTML`); proven by a browser test.
16. A daily report could be created only once per day → any day or month on demand.
17. Mail port 465 (SSL) was not supported → supported.
18. The live video was JPEG-encoded separately for every viewer on the server’s event loop, and even with nobody watching → encoded once, only while watched, released when the browser leaves (tested).
19. Camera: a broken test video made a 100 % CPU loop; the test video played at maximum speed; dead network cameras could hang → paced at the video’s speed, time-outs, bounded retries, big frames shrunk.
20. Fonts came from the internet → bundled (works offline).
21. The dashboard loaded every alert on every refresh → limited.
22. Settings accepted nonsense (negative days, bad URLs) → validated with clear messages.
23. “Enter plate manually” only changed the alert, not the event, owner match or inside list → one correction path updates everything and is audited with old/new values.
24. Retention left picture files on disk → files are deleted too, only inside the data folder.
25. A repeat of the same plate in the other direction within the duplicate window was swallowed → duplicates are per plate **and** direction.
26. Only plates like `ABC-123` were accepted; OCR noise such as “HELLO” became a plate → Pakistani formats incl. year format; noise rejected.
27. Database errors while saving an event were silently lost → red banner on the guard screen; API answers 503 “nothing was saved”.
28. The last Admin could be disabled or deleted → protected.
29. Found by the new tests: the demo loader could create an owner without a vehicle; the vehicle dialog ignored a deactivated owner; the “latest vehicle” card printed “null”; saving then refreshing could show old data; the sound/display popover was see-through; a splash-ring maths error could silently stop the cursor effect → all fixed.

## 5. Honest limits
* Plate finding and reading use general models, not models trained on Pakistani plates; far, blurred or tilted plates can come out unreadable (they go to a person).
* The bike (motorcycle) path and two-line bike plates were not run on real footage here; please test with your own video.
* The real `en_PP-OCRv5_mobile_rec` file downloads on first run (internet once). The automatic tests in this package used a stand-in recogniser for the same pipeline.
* The Kaggle/Colab notebook was executed end to end in a clean environment (install, tests, server start, quick demo, AI on the sample clip), but the public tunnel link and e-mail sending could not be reached from the build environment: please confirm them on Kaggle/Colab with Internet on.
