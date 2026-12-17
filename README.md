# University Gate — Number Plate Recognition System (NPRS)

**Version 3.6** · Built by **Muhammad Ahmar** — BS Artificial Intelligence student at the University of Layyah · [GitHub](https://github.com/itxAhmar) · [LinkedIn](https://www.linkedin.com/in/muhammad-ahmar-5270b3390) · Licensed under MIT (see `LICENSE`, `NOTICE`).

![Gate Security System demo — live vehicle and plate detection at the university gate](docs/demo.gif)

*Live detection at the university gate: vehicles and number plates detected in real time, entry and exit recorded automatically.*


A security-gate assistant for a university. A camera watches the gate, the software finds each vehicle and its number
plate, reads it, checks it against the approved faculty/staff vehicles and records every **entry** and **exit** with
pictures. Guards see the result at once (matched / unknown / unreadable) and make the decision; administrators manage
records, users, reports and settings. It follows the *NPRS SRS v1.2* (see `docs/SRS_TRACEABILITY.md`).

* **CPU only** — no GPU, no CUDA, no PyTorch. ONNX Runtime on an ordinary processor.
* **Offline after the first run** — fonts, icons, sounds and effects are bundled; only the OCR model is downloaded once.
* **Safe by design** — the system never opens a gate and never approves a vehicle by itself.
* **White “liquid” interface** with water-like cursor effects and a different click sound for each kind of click
  (can be turned down or off for slow computers, light or dark theme).

---

## 1. Quick start on Linux with VS Code (CPU only)

```bash
sudo apt install python3 python3-venv python3-pip        # only if missing
unzip university-gate-software-cpu-pipeline.zip && cd ugv
code .                                                    # open the folder in VS Code
```
In the VS Code terminal:
```bash
./setup.sh        # once: creates .venv, installs the small CPU-only packages, downloads the OCR model (internet needed)
./run.sh          # starts the server
```
Open **http://localhost:8000**. First sign-in: **admin / admin123** — you must choose your own password immediately.
In VS Code you can also press **F5** (“University Gate (CPU)”) or use *Terminal → Run Task*.

Windows: double-click `run.bat`. Manual install on any OS:
```bash
pip install -r requirements.txt && pip install --no-deps rapidocr && python backend/main.py
```

## 2. Try it on Kaggle or Google Colab (no installation)
1. Open `notebooks/University_Gate_Kaggle_Colab.ipynb` in Colab (File → Upload notebook) or Kaggle (Create → Import notebook).
2. Upload `university-gate-software-cpu-pipeline.zip` (Colab: the cell asks for it; Kaggle: add it as a *Dataset*, and switch **Internet → On**).
3. Run the cells from top to bottom. The last cell prints a link; open it, sign in, press **Settings → Load demo data**,
   then use the sample video (`samples/gate_test.mp4`) under *Settings → Test video → “a video file already on the server”*.

A cloud notebook cannot reach a camera inside the campus network, which is why the test video exists. The notebook uses
the CPU only (no GPU needed). Everything is explained inside the notebook.

## 3. Who can do what
| | Security guard | Administrator |
|---|---|---|
| Live gate screen, alerts, events, search, daily/monthly reports | ✔ | ✔ |
| Correct plate text / vehicle type | ✔ (if allowed in Settings) | ✔ |
| Record Allow / Refer / Refuse | ✔ | ✔ |
| Owners & vehicles (add, edit, deactivate, delete, photos) | – | ✔ |
| Users, settings, retention, backup, audit history, demo data | – | ✔ |
| Contact numbers | hidden | ✔ |

## 4. The screens
* **Live gate** — live picture with the gate line, the latest vehicle with a big verdict (green *Matched*, red *Unknown*, amber *Unreadable*), owner details, pictures, correction and decision buttons, **Entries** and **Exits** side by side, vehicles inside, what needs attention. A red banner appears if the camera or database fails.
* **Alerts** — the review queue for unknown/unreadable vehicles (Active → Investigating → Acknowledged → Cleared, with notes).
* **Events** — full history with filters, pictures and a detail drawer; administrators can export CSV.
* **Search** — by full/partial plate, owner name, employee ID or department.
* **Reports** — daily or monthly totals and rows; **Print / Save as PDF** and **CSV (Excel)**.
* **Owners & vehicles**, **Users**, **Audit history**, **Settings** (administrators), **Overview** with a “ready for live use?” checklist.

Click the speaker icon (top right) for **Display & sound**: sounds on/off, volume, hover ticks, liquid effects *Full / Lite / Off*, white or dark theme.

## 5. How recognition works
```
camera frame  (every Nth frame only: PROCESS_EVERY_N_FRAMES, default 5)
  └─ YOLO11n (nano, ONNX, CPU) ......... car / motorcycle / bus / truck
       └─ vehicle crop
            └─ YOLOv9-tiny plate detector (ONNX) .... plate, only inside the vehicle crop
                 └─ best-picture selection (sharp, large, contrasty) — at most 3 OCR runs per vehicle
                      └─ en_PP-OCRv5_mobile_rec (ONNX) reads the plate crop
                           └─ clean-up + vote across frames → plate → match → event + pictures + alert if needed
```
* Plate text is normalised: `LEA-4521`, `ABC-123`, `A-123`, `LEA-21-1234` (look-alike letters/digits repaired by position).
* A vehicle is recorded when it **crosses the gate line**; the **direction of travel** decides *entry* or *exit*
  (Settings → direction). The same plate is ignored again for 45 s in the same direction.
* If a model cannot load the app keeps running: no vehicle model → no detections; no plate model → a simple OpenCV finder is used; no OCR → vehicles are tracked and plates show as unreadable.

### Accuracy (please read)
The models are general-purpose, not trained on Pakistani plates. Clear, close, well-lit plates are read well; small,
distant, blurred, dirty or strongly tilted plates may be **unreadable**, and those always go to a person. For good
results mount the camera so the plate is **at least ~120 px wide** where the vehicle crosses the line, avoid strong
backlight, and test with your own video. Misreads can be corrected by the guard; corrections are audited.

## 6. Configuration
Environment variables (or a `ugv.env` file next to `run.sh` — copy `ugv.env.example`):

| Setting | Default | Meaning |
|---|---|---|
| `PROCESS_EVERY_N_FRAMES` | 5 | AI looks at 1 of every N camera frames (lower = more accurate, more CPU) |
| `VEHICLE_MODEL` / `PLATE_MODEL` / `OCR_MODEL` | yolo11n.onnx / yolo-v9-t-384-… / en_PP-OCRv5_mobile_rec | model files / names (in `models/`) |
| `VEHICLE_IMGSZ` | 416 | detector input size (320 = faster, 640 = sees smaller/farther vehicles) |
| `CONFIDENCE_THRESHOLD`, `PLATE_CONFIDENCE_THRESHOLD`, `OCR_CONFIDENCE_THRESHOLD` | 0.40 / 0.40 / 0.55 | minimum confidences |
| `VEHICLE_CLASSES` | car,motorcycle,bus,truck | which classes count |
| `UGV_CPU_THREADS` | auto (max 4) | CPU threads for the AI |
| `UGV_TIMEZONE` | Asia/Karachi | where a “day” starts (also in Settings) |
| `UGV_HOST`, `UGV_PORT` | 0.0.0.0, 8000 | server address (use `127.0.0.1` if only this PC needs it) |
| `UGV_DATA_DIR` | `./data` | database, pictures, photos |
| `UGV_MAX_UPLOAD_MB` | 300 | largest test video upload |
| `UGV_OCR_MODEL_PATH` | – | use an OCR `.onnx` file you copied by hand (fully offline PCs) |

Everything else (camera link, gate line, direction, duplicate window, retention, e-mail, permissions) is in **Settings**.

## 7. Data, backup and privacy
* All data lives in the `data/` folder: `gate.db` (SQLite), `event_images/`, `photos/`. **Copy that folder for a complete backup**; Settings → *Download backup* saves the database part as one JSON file (no mail password inside).
* Retention is **off by default** (keep everything). The university decides the period; set it in Settings → Retention.
* Use only fictional data until the university approves real records (SRS 1.1). *Settings → Demo data* loads ~14 fictional vehicles and removes them again (with every test-video event) before live use.
* Passwords are stored as PBKDF2 hashes; sessions are hashed too. Forgot the password? Stop the server and run `python3 reset_password.py` (sets `admin` back to `admin123`; no data lost).

## 8. Tests
```bash
.venv/bin/pip install pytest httpx psutil
.venv/bin/python -m pytest tests -q                       # 90 automatic checks of the API, rules and security
.venv/bin/python test_ocr.py [car_photo.jpg]              # AI self-test (vehicle → plate → OCR with timings)
.venv/bin/python tests/run_pipeline_check.py samples/gate_test.mp4   # real models end to end
```
Browser tests (`tests/ui/*.mjs`, run with `BT=/some/folder tests/ui/run_ui.sh t_interact.mjs seed` after `npm i puppeteer-core @sparticuz/chromium` in that folder) cover sign-in, every screen, forms, roles,
hostile text (no script injection), sounds, cursor effects, dark theme and phone width.

## 9. Troubleshooting
| Problem | Fix |
|---|---|
| Log says `OCR model could NOT be loaded` | internet is needed once: run `.venv/bin/python download_models.py` |
| Everything is “Unreadable” | camera too far/dark; raise `VEHICLE_IMGSZ` to 640; lower `OCR_CONFIDENCE_THRESHOLD` to 0.45; test with `test_ocr.py photo.jpg` |
| PC is slow | `PROCESS_EVERY_N_FRAMES=8`, `VEHICLE_IMGSZ=320`, `UGV_CPU_THREADS=2`, effects *Lite/Off* |
| Days start at the wrong hour | Settings → Time zone (default Asia/Karachi) |
| Live picture does not move behind some networks/tunnels | the screen switches to still pictures automatically |
| Locked out after wrong passwords | wait 5 minutes, or restart the server |
| Camera link | `rtsp://user:password@camera-ip:554/stream1` — try it in VLC first |

## 10. Project layout
```
backend/   main.py (API + workers)  database.py  auth.py  plates.py  timeutil.py  config.py
           detector.py  ai_models.py  plate_locator.py  ocr_engine.py  camera.py  tracker.py
frontend/  index.html  css/  js/ (main, sfx, fx, ui, api, views/*)  fonts/ (OFL)
models/    yolo11n.onnx  yolo-v9-t-384-license-plates-end2end.onnx   (+ the OCR model after setup)
tests/     test_*.py  run_pipeline_check.py  ui/*.mjs        docs/  notebooks/  samples/
```
Licences: Outfit and Barlow Condensed fonts (SIL OFL, in `frontend/fonts/`), YOLO11n (Ultralytics, AGPL-3.0), the plate detector from the *open-image-models* project, PP-OCRv5 (Apache-2.0). Check the licence terms before any commercial or public deployment.

## Selectable AI models

| Category | Light (default) | Medium | Heavy |
|---|---|---|---|
| Vehicle detection | YOLO11n | YOLO11s | YOLO11m |
| Plate detection | YOLOv9-tiny | YOLO11s | YOLO11m |
| OCR | PP-OCRv5 Mobile | FastPlateOCR CCT-XS v2 Global | FastPlateOCR CCT-S v2 Global |

**Install:** `pip install -r requirements.txt`, `pip install --no-deps rapidocr`, then `python download_models.py --all` (internet needed once).
Sources: Ultralytics assets (vehicle), [MorseTechLab](https://huggingface.co/morsetechlab/yolov11-license-plate-detection) (YOLO11 plate, AGPL-3.0), open-image-models (YOLOv9-t), ankandrew FastPlateOCR releases.

**Settings:** sign in as administrator, open Settings, AI Engine. Pick any combination. **Test** loads the models without changing anything, **Apply** saves and switches now, **Save** takes effect after restart.

**CPU/GPU:** CUDA, then DirectML, then CPU. For NVIDIA: `pip uninstall onnxruntime`, `pip install onnxruntime-gpu`; for Windows DirectML use `onnxruntime-directml`. `UGV_DEVICE=cpu` forces CPU. The card shows the provider in use. These notes replace any earlier "CPU only" statement.

**Testing:** `python -m pytest tests`, then `python download_models.py --all`, then Test/Apply in Settings.

## Contributors

- **Muhammad Ahmar** ([@itxAhmar](https://github.com/itxAhmar)) — author and maintainer
- **Fouz Khan** ([@fouzbuilds](https://github.com/fouzbuilds)) — collaborator; helped out with the heavy accuracy update (v3.6): multi-frame voting, plate crop enhancement, Pakistani plate format correction with fuzzy database match, and the Ultra tier plan. See [CONTRIBUTORS.md](CONTRIBUTORS.md).
