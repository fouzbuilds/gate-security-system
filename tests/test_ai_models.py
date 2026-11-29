"""Device selection (GPU with honest CPU fallback) and AI model management.
Real model files are used when present (models/ or UGV_TEST_MODELS); those tests are skipped otherwise.
GPU *hardware* cannot be exercised on a CPU-only machine: the GPU tests below check the selection / fallback / reporting logic
(with ONNX Runtime's provider list simulated) and, where possible, the real refusal of ONNX Runtime to start CUDA."""
import hashlib
import http.server
import os
import shutil
import threading

import pytest
from conftest import ROOT

import config
import device
import model_manager as mm

SRC = os.environ.get("UGV_TEST_MODELS") or os.path.join(ROOT, "models")
VEH, PLA = os.path.join(SRC, "yolo11n.onnx"), os.path.join(SRC, "yolo-v9-t-384-license-plates-end2end.onnx")
have_models = pytest.mark.skipif(not (os.path.isfile(VEH) and os.path.isfile(PLA)), reason="model files not present")


@pytest.fixture()
def mdir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MODELS_DIR", str(tmp_path))
    return tmp_path


# ---------------- device selection ----------------
def test_cpu_setting_never_requests_a_gpu(monkeypatch):
    monkeypatch.setattr(config, "DEVICE", "cpu")
    monkeypatch.setattr(device, "available_providers", lambda: ["CUDAExecutionProvider", "CPUExecutionProvider"])
    assert device.wanted_providers() == []


def test_auto_picks_first_available_gpu_provider(monkeypatch):
    monkeypatch.setattr(config, "DEVICE", "auto")
    monkeypatch.setattr(device, "available_providers", lambda: ["DmlExecutionProvider", "CUDAExecutionProvider", "CPUExecutionProvider"])
    assert device.wanted_providers() == ["CUDAExecutionProvider"]
    monkeypatch.setattr(device, "available_providers", lambda: ["CPUExecutionProvider"])
    assert device.wanted_providers() == []


def test_explicit_provider_missing_is_reported_not_hidden(monkeypatch):
    monkeypatch.setattr(config, "DEVICE", "cuda")
    monkeypatch.setattr(device, "available_providers", lambda: ["CPUExecutionProvider"])
    assert device.wanted_providers() == []


@have_models
def test_missing_gpu_falls_back_to_cpu_and_says_why(monkeypatch):
    """CUDA 'available' on paper but unusable (as on a PC without drivers): the model must still load, on CPU, with a reason."""
    monkeypatch.setattr(config, "DEVICE", "cuda")
    monkeypatch.setattr(device, "available_providers", lambda: ["CUDAExecutionProvider", "CPUExecutionProvider"])
    s = device.create_session(PLA, "plate_test")
    info = device.MODELS["plate_test"]
    assert s.get_providers()[0] == "CPUExecutionProvider" and info["provider"] == "CPUExecutionProvider"
    assert info["fallback"] and "CUDA" in info["fallback"]
    assert device.summary()["models"]["plate_test"]["gpu"] is False


@have_models
def test_cpu_session_really_runs_and_is_timed(monkeypatch):
    import numpy as np
    monkeypatch.setattr(config, "DEVICE", "auto")
    monkeypatch.setattr(device, "available_providers", lambda: ["CPUExecutionProvider"])
    s = device.create_session(PLA, "plate_cpu")
    out = s.run(None, {s.get_inputs()[0].name: np.zeros((1, 3, 384, 384), np.float32)})
    assert out and device.MODELS["plate_cpu"]["provider"] == "CPUExecutionProvider" and device.MODELS["plate_cpu"]["fallback"] == ""
    device.record("plate_cpu", 12.0); device.record("plate_cpu", 14.0)
    assert device.MODELS["plate_cpu"]["runs"] == 2 and 12 <= device.MODELS["plate_cpu"]["avg_ms"] <= 14


def test_gpu_reporting_logic_with_a_simulated_provider(monkeypatch, tmp_path):
    """SIMULATION: a fake ONNX Runtime session that claims the CUDA provider is active -> summary reports GPU."""
    import onnxruntime as ort
    class FakeSession:
        def __init__(self, path, sess_options=None, providers=None): self._p = [providers[0][0] if isinstance(providers[0], tuple) else providers[0]]
        def get_providers(self): return self._p
    monkeypatch.setattr(ort, "InferenceSession", FakeSession)
    monkeypatch.setattr(config, "DEVICE", "auto")
    monkeypatch.setattr(device, "available_providers", lambda: ["CUDAExecutionProvider", "CPUExecutionProvider"])
    device.MODELS.clear()
    device.create_session("a.onnx", "vehicle"); device.create_session("b.onnx", "plate")
    sm = device.summary()
    assert sm["gpu_active"] and sm["all_on_gpu"] and sm["models"]["vehicle"]["provider"] == "CUDAExecutionProvider"
    device.MODELS.clear()


# ---------------- model manager ----------------
@have_models
def test_roles_are_detected_from_real_tensor_shapes():
    assert mm.inspect(VEH)["role"] == "vehicle" and mm.inspect(PLA)["role"] == "plate"
    assert mm.verify(VEH, "plate")["ok"] is False and "looks like a 'vehicle'" in mm.verify(VEH, "plate")["error"]
    assert mm.verify(PLA, "plate")["ok"] is True


def test_garbage_files_are_rejected(mdir):
    f = mdir / "fake.onnx"; f.write_bytes(b"x" * 200_000)
    assert mm.verify(str(f))["ok"] is False
    small = mdir / "tiny.onnx"; small.write_bytes(b"x")
    assert "too small" in mm.verify(str(small))["error"]


@have_models
def test_existing_compatible_file_is_reused_without_download(mdir, monkeypatch):
    shutil.copy(VEH, mdir / "my-trained-vehicle.onnx")
    monkeypatch.setattr(mm, "download", lambda *a, **k: pytest.fail("must not download when a compatible model exists"))
    p = mm.resolve("yolo11n.onnx", "vehicle")
    assert os.path.basename(p) == "my-trained-vehicle.onnx"


def test_missing_required_model_without_download_gives_exact_instructions(mdir, monkeypatch):
    monkeypatch.setattr(config, "AUTO_DOWNLOAD_MODELS", False)
    with pytest.raises(FileNotFoundError) as e:
        mm.resolve("yolo11n.onnx", "vehicle")
    assert "github.com/ultralytics/assets" in str(e.value) and str(mdir) in str(e.value)


def test_unknown_custom_model_missing_explains_how_to_add_it(mdir):
    with pytest.raises(FileNotFoundError) as e:
        mm.resolve("my-own.onnx", "vehicle")
    assert "docs/MODELS.md" in str(e.value)


class _Serve(http.server.BaseHTTPRequestHandler):
    payload = b""
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Length", str(len(_Serve.payload))); self.end_headers(); self.wfile.write(_Serve.payload)
    def log_message(self, *a): pass


def _entry(url, data, **over):
    e = {"id": "t", "role": "plate", "file": "dl-test.onnx", "required": True, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
         "url": url, "source": "local test server", "what": "", "license": ""}
    e.update(over); return e


@have_models
def test_download_is_verified_and_corrupt_files_are_discarded(mdir):
    data = open(PLA, "rb").read()
    _Serve.payload = data
    srv = http.server.HTTPServer(("127.0.0.1", 0), _Serve); threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/m.onnx"
    try:
        p = mm.download(_entry(url, data))                                    # good: size + hash + loads as 'plate'
        assert os.path.getsize(p) == len(data) and not os.path.exists(p + ".part")
        os.remove(p)
        with pytest.raises(ValueError, match="SHA-256"):                      # tampered / changed upstream
            mm.download(_entry(url, data, sha256="0" * 64))
        assert not os.path.exists(p) and not os.path.exists(p + ".part")
        with pytest.raises(ValueError, match="size"):
            mm.download(_entry(url, data, size=len(data) + 5))
        _Serve.payload = b"<html>error page</html>" * 10000                    # a web page instead of a model
        with pytest.raises(ValueError):
            mm.download(_entry(url, data, size=None, sha256=None))
        assert not os.path.exists(p)
    finally:
        srv.shutdown()


@have_models
def test_status_report_lists_required_optional_missing_and_extra(mdir):
    shutil.copy(VEH, mdir / "yolo11n.onnx"); shutil.copy(PLA, mdir / "renamed-plate-model.onnx")
    st = mm.status(deep=True)
    by = {r["id"]: r for r in st["models"]}
    assert by["yolo11n"]["state"] == "ready" and by["yolo11n"]["hash"] == "matches"
    assert by["yolo-v9-t-384-plate"]["state"] == "missing" and by["yolo11s"]["required"] is False
    assert any(x["file"] == "renamed-plate-model.onnx" and x["detected_role"] == "plate" for x in st["reusable_files"])
    assert st["roles"]["plate"]["ready"] is True                              # reusable file counts
    assert st["all_required_ready"] is False                                  # OCR still missing


def test_registry_is_sane():
    ids = [e["id"] for e in mm.REGISTRY]
    assert len(ids) == len(set(ids))
    assert {e["role"] for e in mm.REGISTRY if e["required"]} == {"vehicle", "plate", "ocr"}
    for e in mm.REGISTRY:
        assert e["url"].startswith("https://") and e["license"]
        if e["required"]:
            assert e["sha256"] and len(e["sha256"]) == 64


# ---------------- API ----------------
def test_ai_status_and_models_endpoints_are_admin_only(admin, guard):
    from conftest import make_client
    assert make_client().get("/api/ai/status").status_code == 401
    assert guard.get("/api/ai/status").status_code == 403 and guard.get("/api/models/status").status_code == 403
    r = admin.get("/api/ai/status")
    assert r.status_code == 200 and r.json()["requested"] in ("auto", "cpu") and "available_providers" in r.json()
    m = admin.get("/api/models/status")
    assert m.status_code == 200 and m.json()["models"] and "roles" in m.json()


# ---------------- custom (Kaggle-trained) plate models in Ultralytics layout ----------------
def test_ultralytics_plate_export_is_decoded_with_nms():
    import numpy as np
    from ai_models import decode_yolo_plate
    p = np.zeros((1, 5, 6), np.float32)                                     # [1, 4+1, N]: cx, cy, w, h, score
    p[0, :, 0] = [100, 50, 60, 20, 0.90]; p[0, :, 1] = [102, 51, 62, 21, 0.80]      # same plate twice -> NMS keeps the best
    p[0, :, 2] = [300, 200, 50, 18, 0.30]                                    # below threshold
    p[0, :, 3] = [250, 120, 40, 15, 0.70]                                    # second, separate plate
    out = decode_yolo_plate(p, 0.40)
    assert len(out) == 2 and abs(out[0][4] - 0.9) < 1e-6 and abs(out[0][0] - 70) < 1e-3 and abs(out[0][2] - 130) < 1e-3
    assert decode_yolo_plate(np.zeros((1, 5, 40), np.float32), 0.4) == []


def test_ultralytics_layout_is_recognised_as_a_plate_model_but_vehicle_models_are_not_confused(monkeypatch):
    class S:
        def __init__(s, i, o, meta=None): s._i, s._o, s._m = i, o, meta or {}
        def get_inputs(s): return [type("T", (), {"shape": s._i, "name": "images"})]
        def get_outputs(s): return [type("T", (), {"shape": s._o, "name": "o"})]
        def get_modelmeta(s): return type("M", (), {"custom_metadata_map": s._m})
    import onnxruntime as ort
    def role_of(i, o, meta=None):
        monkeypatch.setattr(ort, "InferenceSession", lambda *a, **k: S(i, o, meta))
        return mm.inspect("x.onnx")["role"]
    assert role_of([1, 3, 640, 640], [1, 5, 8400]) == "plate"            # one-class Ultralytics export
    assert role_of([1, 3, 640, 640], [1, 84, 8400]) == "vehicle"         # COCO export
    assert role_of([1, 3, 640, 640], [1, 6, 8400]) == "plate"
    assert role_of([1, 3, 384, 384], ["batch", 7]) == "plate"
    assert role_of([1, 3, 48, 320], [1, 40, 6625], {"character": "abc"}) == "ocr"
