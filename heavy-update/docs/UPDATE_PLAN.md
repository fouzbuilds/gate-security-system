# NPRS Heavy Update — best accuracy, models still changeable in Settings

Goal: read distant and mildly blurry plates as well as possible at a
university gate where the guard stops vehicles (10–15 km/h, speed bump),
while keeping the existing Light/Medium/Heavy model selection in Settings.

Current 9 selectable models (v3.4/v3.5):
- Vehicle: YOLO11n / YOLO11s / YOLO11m
- Plate: YOLOv9-tiny / YOLO11s plate / YOLO11m plate
- OCR: PP-OCRv5 Mobile / FastPlateOCR CCT-XS v2 / FastPlateOCR CCT-S v2
- 27 combinations, selectable in Settings. Keep this exactly as is.

## Updates, in priority order

### 1. Multi-frame voting + best frame (biggest gain for blur)
- While a vehicle is tracked, run plate+OCR on many frames, not one.
- Score each frame's sharpness (variance of Laplacian).
- Vote: plate text weighted by votes + OCR confidence + sharpness.
- Ready code: `code/plate_voting.py` (PlateVoter, sharpness_score).
- Integrate: tracker keeps one PlateVoter per vehicle track; final plate
  comes from voter.result() when the vehicle leaves / guard decides.

### 2. Plate crop enhancement before OCR
- Upscale small crops to ~320px wide, CLAHE contrast, unsharp mask.
- Ready code: `code/plate_enhance.py` (enhance_plate).
- Integrate: call on every plate crop right before the OCR engine.

### 3. Pakistani format correction + fuzzy database match
- Fix O/0, I/1, S/5, B/8 etc. by position (letters then digits).
- Fuzzy-match the read against registered plates; show the guard
  "probably this registered vehicle" when ratio >= 0.75.
- Ready code: `code/plate_format.py` (fix_format, fuzzy_match).

### 4. New "Ultra" tier in Settings (models still changeable)
- Add a 4th tier next to Light/Medium/Heavy:
  - Vehicle Ultra: YOLO11x (optional, small gain)
  - Plate Ultra: YOLO11x plate fine-tune at 1280px input (main gain
    for distant/small plates, ~220 MB, slower)
  - OCR Ultra: keep FastPlateOCR CCT-S v2 (largest in its family);
    optionally add PARSeq as an alternative heavy OCR later.
- Same registry pattern as ai_models.REGISTRY, just one more tier key.
- Ultra models download on first selection only, like the others.

### 5. Low-confidence alert for the guard
- If voter.confident() is False or OCR confidence is low, show a red
  warning "Plate saaf nahi parhi gayi — khud check karein" instead of
  silently saving a guessed number.

### 6. Fine-tune on our own plates (later, biggest long-term gain)
- Collect plate crops from the university gate (with permission),
  label them, fine-tune the plate detector + FastPlateOCR on Pakistani
  plates. Even a few thousand crops help a lot.

## Honest limits
- 100% accuracy is not possible. Heavy blur destroys the information;
  no model can recover it. Voting + best frame + enhancement is the
  correct fix, not only a bigger model.
- Heavy/Ultra on CPU is slower (~1s/frame). Fine at a gate where the
  guard stops vehicles; frames can be buffered and processed after a
  verified vehicle passes without stopping.

## Suggested default for our gate
Heavy + Heavy + Heavy now; Ultra plate when available.
