# NPRS 3.0 upgrade: what changed, what was tested, what was not

## Implemented
| Area | Result |
|---|---|
| Branding | Original UL logo extracted unchanged from the PPTX (`frontend/assets/brand/ul-logo-original.png`; resized copies + favicon). Intro (logo + detection-scan animation, ~3.5 s, skippable, reduced-motion aware), landing page, sign-in / activation / reset pages from the deck's tokens (#242424, #0C9454, #FC9414, Georgia/Arial). App shell re-skinned to the same palette. |
| Accounts | Admin invites by name + e-mail + role; branded HTML e-mail (logo embedded) with single-use link (72 h default, only a SHA-256 hash stored); activation asks to confirm the invited e-mail, sets the first password, signs in; forgot-password reset; sign-in by user name or e-mail; resend / cancel invitation; change e-mail; legacy "create with temporary password" kept. Per-IP and per-address rate limits; generic answers prevent account enumeration. |
| Google | Real OpenID Connect code flow (state + nonce + PKCE, server-side code exchange, claim checks). Invited + activated users only, same e-mail, Google account id pinned, never creates users or touches roles, refusals audited. Button is shown only when configured. |
| Scrolling | Root cause: `.shell` grid row was `auto`, so the content column grew to its content and `body{overflow:hidden}` clipped it (measured 2016 px column in a 720 px window). Fixed with a bounded row and `min-height:0` chain; sign-in screens made scrollable on short screens; mobile sticky behaviour preserved. |
| GPU | `device.py`: provider selection (CUDA / DirectML / ROCm / CoreML / TensorRT / OpenVINO), provider read back from the live session, CPU fallback with reason, per-model timing, Settings → AI engine, `/api/ai/status`. Removed `CUDA_VISIBLE_DEVICES=""` from `run.sh`, `run.bat` and the code (it made a GPU impossible). `requirements-gpu.txt`, `setup.sh --gpu`. |
| Models | `model_manager.py` + `tools/models.py`: required vs optional, reuse by tensor shape, pinned SHA-256, verified download, `/api/models/status`. Ultralytics-exported plate models now supported. |
| Training | `docs/TRAINING.md`, `training/train_plate_detector.py`, `training/data.example.yaml` (outside the production app). |

## Tests actually executed (in the build environment, Linux, CPU only)
* **Automated API / unit tests:** 133 passed, 1 skipped, 1 failed. The original suite had 89 passing + the same 1 failure before any change.
  The failing test (`test_zzz_bootstrap`) needs `samples/gate_test.mp4`, which was not in the supplied ZIP. The skipped one is an existing order-dependent test.
  New: 14 invitation/reset tests, 14 Google tests (including a real local HTTP server standing in for Google's token endpoint), 17 device/model tests.
* **Browser tests (Chromium, Playwright): 38 of 38 checks passed**: intro, logo integrity, landing, wheel scrolling on every screen at 1366x720, touch scrolling on phone width,
  login, wrong password, forced password change, invite through the UI, activation (wrong e-mail refused, success, used link rejected), sign-in by e-mail, sign-out, forgot screen, Google error message, short landscape phone, console errors.
* **Real AI on CPU:** vehicle + plate models ran on a public test photo (bus found at 0.90, plate crop located, ~26-35 ms per detection frame).
* **Fresh-install check:** unzipped into an empty folder, `download_models.py` fetched and verified both GitHub models, the server started, `/api/ai/status` correctly reported CPU for both models and the missing OCR model.
* **Database upgrade:** an original v2 database was upgraded to v3, twice (idempotent), keeping the admin account.

## NOT tested, and why (please read)
1. **GPU inference on real GPU hardware**: the build machine has no GPU. Provider selection, fallback and reporting were tested (with a simulated provider list, and with ONNX Runtime really refusing CUDA), but no model has run on a GPU, and no speed-up is claimed.
2. **Live Google sign-in**: needs your Google Cloud credentials. Everything except Google's own servers was tested.
3. **Real SMTP delivery**: no mail server here; the e-mail text/HTML is built and covered by tests, delivery is not.
4. **OCR accuracy with the real PP-OCRv5 model**: its host (ModelScope) is blocked in the build environment. The OCR code path ran with a different recogniser bundled in the rapidocr package (plumbing only, not accuracy); the first start on your machine downloads the real model. **Detection-accuracy regression against your own gate video was not possible** (no video supplied); the detection thresholds and post-processing were not changed.
5. Windows `run.bat` and macOS were not executed.
6. The full existing Puppeteer browser tests in `tests/ui` were not re-run (they need Node tooling); the new Playwright run covers the changed screens.

## Campus imagery
`ul.edu.pk` could not be reached from the build environment and no official campus photograph could be downloaded and verified, so none is used. Backgrounds are built from the logo's verified colours only. To add a photo, you can set it as a CSS background on `.l-hero` in `frontend/css/brand.css`.
