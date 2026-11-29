# GPU acceleration

**The default install runs on the CPU and needs no GPU.** NPRS uses a GPU only when ONNX Runtime can really start one, and it tells you exactly what happened (Settings → *AI engine*, `GET /api/ai/status`, and the start-up log). If anything fails it falls back to the CPU and says why; detection still works.

## What runs where
| Step | GPU? |
|---|---|
| Vehicle detector (YOLO11n) | yes, when a GPU provider is active |
| Plate detector (YOLOv9-tiny) | yes |
| Plate reader (PP-OCRv5 via RapidOCR) | yes for CUDA / DirectML / CoreML providers |
| Video decoding, resizing, tracking, NMS, drawing | CPU (OpenCV). Not changed |

For a single camera the CPU is usually enough (about 25 to 35 ms per vehicle-detection frame on a modest CPU in our test). A GPU helps most with a bigger model (e.g. `yolo11s`), several cameras, or a weak CPU.

## Settings (`ugv.env`)
```
UGV_DEVICE=auto     # auto (default) | cpu | cuda | tensorrt | directml | rocm | coreml | openvino
UGV_GPU_ID=0        # which GPU if there are several
```
`cpu` never touches a GPU. A named provider is required; if it cannot load, the model runs on the CPU and the reason is logged and shown in Settings.

## NVIDIA (CUDA)
Needs: an NVIDIA GPU, a current driver, **CUDA 12.x and cuDNN 9** installed on the computer.
```
./setup.sh --gpu            # Linux: installs onnxruntime-gpu instead of onnxruntime
```
Windows: `pip uninstall -y onnxruntime`, `pip install onnxruntime-gpu`, then create an empty file named `.gpu` in the project folder (so `run.bat` does not reinstall the CPU runtime). Never keep both packages installed.

## Any Windows GPU (NVIDIA / AMD / Intel, DirectX 12)
`pip uninstall -y onnxruntime`, `pip install onnxruntime-directml`, create the `.gpu` file, set `UGV_DEVICE=directml`.

## Check that it works
1. Start NPRS and open **Settings → AI engine**: each model shows a **GPU** or **CPU** badge, the provider name and its average milliseconds. A badge says GPU only when ONNX Runtime reports the GPU provider as the active one.
2. Or run `python tools/benchmark_ai.py` (times the models on a test picture, once with `cpu` and once with `auto`).

## If it says CPU although you have a GPU
Read the yellow reason under the model. Typical causes: `onnxruntime-gpu` not installed (only `CPUExecutionProvider` found), CUDA/cuDNN version mismatch or missing from `PATH`, old driver. The ONNX Runtime CUDA table of compatible versions is at <https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html>.

## Accuracy
Moving to the GPU does not change the models, thresholds or post-processing, so detections stay the same except for tiny floating-point differences.
