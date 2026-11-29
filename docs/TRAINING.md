# Training your own model with Kaggle (optional)

The gate application only **detects and reads**. Training happens elsewhere (Kaggle, Colab, a GPU PC) and you bring back one `.onnx` file. Nothing in NPRS needs training to work.

## Which model is worth training?
- **Plate detector**: most useful. Local plates (Punjab / Layyah formats, angles of your gate camera) are the usual weak point.
- **Plate reader (OCR)**: only if reading is the proven problem; needs a character-recognition dataset and PaddleOCR training. Start with better plate crops and camera placement first.
- **Vehicle detector**: the COCO model is normally enough.

## Dataset layout (Ultralytics YOLO format)
```
my-plate-dataset/
  images/train/*.jpg   images/val/*.jpg   images/test/*.jpg
  labels/train/*.txt   labels/val/*.txt   labels/test/*.txt
```
- Images: JPG or PNG, at least 640 px on the long side, taken from **your gate camera view** where possible (day, night, rain, glare, partly hidden plates).
- One `.txt` per image, same file name. One line per plate: `0 cx cy w h`, all values 0 to 1 relative to the image. An image without plates has an empty `.txt`.
- Split **by vehicle / session, not by frame**, so near-identical frames never sit in both train and val: about 70 % train, 20 % val, 10 % test. The test set is used once, at the very end.
- 1,000+ labelled plates is a good start; 3,000+ is comfortable. Label with Roboflow, CVAT or LabelImg (export "YOLO").
- Check the dataset licence on Kaggle before using it for the university. Never publish gate-camera pictures of real vehicles without permission.

## Steps on Kaggle
1. New Notebook → add your dataset → turn on **GPU** (Settings → Accelerator).
2. Upload `training/train_plate_detector.py` and `training/data.example.yaml` (rename to `data.yaml`, set `path`).
3. ```
   !pip install ultralytics
   !python train_plate_detector.py --data data.yaml --epochs 80 --imgsz 640
   ```
4. Look at precision, recall and mAP50 on the **test** split (printed at the end). Also try the model on pictures from your own gate.
5. Download `runs/plate/weights/best.onnx`.

## Bring it into NPRS
```
python tools/models.py verify best.onnx --role plate     # must say COMPATIBLE
python tools/models.py use best.onnx --role plate        # copies to models/ and writes PLATE_MODEL=... in ugv.env
```
Restart NPRS. Compare against the default plate model on the same recorded gate video before going live: keep the new one only if it finds more real plates without more false alerts. Switch back by deleting the `PLATE_MODEL=` line.

## Export rules (why `verify` may refuse a file)
Static input `1x3xSxS` (`dynamic=False`), opset 12 to 17, **no embedded NMS** (`nms=False`), single class or a few classes. The script already does this. A `.pt` file cannot be used directly; it must be exported to ONNX.

## Licence reminder
Ultralytics is AGPL-3.0. Training with it is fine; the resulting weights inherit that licence. The NPRS application itself does not include Ultralytics.
