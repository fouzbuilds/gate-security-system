# AI models

NPRS needs **three** models. `python tools/models.py status` lists them, what is present, missing or reusable, and what to do.

| Role | Default file | What it does | Required | Licence |
|---|---|---|---|---|
| vehicle | `yolo11n.onnx` (11 MB) | finds cars, motorcycles, buses, trucks | yes | AGPL-3.0 (Ultralytics) |
| plate | `yolo-v9-t-384-license-plates-end2end.onnx` (8 MB) | finds the number plate inside the vehicle picture | yes | MIT repository (open-image-models) |
| ocr | `en_PP-OCRv5_rec_mobile.onnx` (small) | reads the characters on the plate | yes | Apache-2.0 (PaddleOCR / RapidOCR) |
| vehicle | `yolo11s.onnx` | **optional**: more accurate for distant vehicles, slower | no | AGPL-3.0 |
| plate | `yolo-v9-s-608-license-plates-end2end.onnx` | **optional**: finds smaller plates, slower | no | MIT repository |
| plate | `yolo-v9-t-640-license-plates-end2end.onnx` | **optional**: tiny model at 640 px | no | MIT repository |

Licence note: the Ultralytics YOLO11 weights are AGPL-3.0. That is fine for the university's own gate system; read the licence before redistributing or selling it. The pipeline itself needs no Ultralytics or PyTorch package.

## How models are found
1. The file named in `ugv.env` (`VEHICLE_MODEL`, `PLATE_MODEL`) inside `models/`.
2. If it is missing, **any compatible `.onnx` already in `models/`** is reused (checked by its real input/output shapes, not its name). You never download a model twice.
3. If still missing and it is a required model, it is downloaded once from its official source (GitHub releases; the OCR model through RapidOCR) with size and SHA-256 verification, and test-loaded. Disable with `UGV_AUTO_DOWNLOAD_MODELS=0`.
4. Otherwise start-up reports the exact link and folder. Optional models are **never** downloaded automatically.

## Commands
```
python download_models.py                          # missing REQUIRED models only
python tools/models.py status
python tools/models.py download --optional yolo11s
python tools/models.py verify my-model.onnx --role plate
python tools/models.py use my-model.onnx --role plate   # copies into models/ and selects it in ugv.env
```
Manual download (if the computer has no internet): get the file from the URL shown by `status`, save it into `models/`, run `status` again.

## What "compatible" means
- **vehicle**: input `[1,3,H,W]`, output `[1,84,N]` = YOLO head with the 80 COCO classes (NPRS uses car, motorcycle, bus, truck). A custom vehicle model with other classes is *not* compatible; use COCO ordering.
- **plate**: either an end-to-end export with rows `[batch,x1,y1,x2,y2,class,score]`, or an Ultralytics export `[1,4+nc,N]` with 1-8 classes (e.g. one-class `license_plate`).
- **ocr**: a PP-OCR recogniser with its character list embedded. Set `UGV_OCR_MODEL_PATH` to use your own file.

If `verify` says incompatible it prints what the file actually is, so you can export again correctly (see `docs/TRAINING.md`).
