# Copyright (c) 2026 Muhammad Ahmar. Licensed under the MIT License — see LICENSE.
"""End-to-end check with the REAL models: starts the server, plays a test video through the AI, and verifies
events, pictures, the live stream (and that it stops when the browser leaves) and camera-failure behaviour.
Usage: python tests/run_pipeline_check.py path/to/test_video.mp4      (needs the OCR model; see README)"""
import os, subprocess, sys, tempfile, time, shutil
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
video = os.path.abspath(sys.argv[1])
data = tempfile.mkdtemp(prefix="ugv_pipe_")
port = 8124
env = dict(os.environ, UGV_DATA_DIR=data, UGV_HOST="127.0.0.1", UGV_PORT=str(port), PROCESS_EVERY_N_FRAMES="3", UGV_SKIP_MAINTENANCE="1")
env.pop("UGV_SKIP_AI", None)
log = open(os.path.join(data, "server.log"), "w")
srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "backend", "main.py")], env=env, stdout=log, stderr=subprocess.STDOUT)
base = f"http://127.0.0.1:{port}"
s = requests.Session(); s.headers["X-UGV"] = "1"
fails = []
def check(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), name, extra); 
    if not cond: fails.append(name)
try:
    for _ in range(60):
        try:
            if requests.get(base + "/api/health", timeout=1).ok: break
        except Exception: time.sleep(0.5)
    assert s.post(base + "/api/auth/login", json={"username": "admin", "password": "admin123"}).ok
    assert s.post(base + "/api/auth/change-password", json={"current_password": "admin123", "new_password": "Admin#Pass1"}).ok
    check("demo data loads", s.post(base + "/api/demo/load").json()["vehicles"] == 14)
    check("test video accepted by server path", s.post(base + "/api/settings/fallback-video-path", json={"path": video}).ok)
    t0 = time.time(); ev = None; st = {}
    while time.time() - t0 < 90:
        st = s.get(base + "/api/camera/status").json()
        items = s.get(base + "/api/events", params={"limit": 50}).json()["items"]
        ev = next((e for e in items if e["plate"] == "SAU-5341"), None)
        if ev: break
        time.sleep(1)
    print("camera:", st)
    check("AI models are ready (vehicle + OCR)", st.get("detector_ready") is True and not st.get("detector_error"), st.get("detector_error", ""))
    check("camera shows the test-video mode", st.get("status") == "fallback" and st.get("source") == "test_video")
    check("the plate in the video was read and matched to the demo owner", bool(ev) and ev["status"] == "MATCHED" and ev["owner"].startswith("Ayesha"), str(ev and (ev["plate"], ev["status"], ev["direction"], ev["source"])))
    if ev:
        check("direction is the real travel direction (down = entry)", ev["direction"] == "ENTRY")
        check("event is tagged as test video + demo", ev["source"] == "test_video" and ev["is_demo"] == 1)
        r1 = s.get(base + f"/api/events/{ev['id']}/image"); r2 = s.get(base + f"/api/events/{ev['id']}/image", params={"kind": "plate"})
        check("vehicle picture saved", r1.status_code == 200 and r1.content[:2] == b"\xff\xd8", f"{len(r1.content)} bytes")
        check("plate picture saved", r2.status_code == 200 and r2.content[:2] == b"\xff\xd8", f"{len(r2.content)} bytes")
        print("recognition time:", ev["process_ms"], "ms; confidence", ev["confidence"])
    # live stream: frames arrive while somebody watches, and the server stops encoding once the browser leaves
    import threading
    r = s.get(base + "/video_feed", stream=True, timeout=10); got = {"n": 0, "buf": b""}; stop = threading.Event()
    def reader():
        for chunk in r.iter_content(8192):
            got["buf"] += chunk[-200000:]; got["n"] += chunk.count(b"--frame")
            if stop.is_set(): break
    th = threading.Thread(target=reader, daemon=True); th.start()
    time.sleep(3); viewers_now = s.get(base + "/api/camera/status").json()["viewers"]
    stop.set(); r.close(); time.sleep(1.5)
    viewers_after = s.get(base + "/api/camera/status").json()["viewers"]
    check("live stream delivers pictures", got["n"] >= 5, f"{got['n']} frames in 3 s")
    check("stream counted while watched and released after the browser leaves", viewers_now == 1 and viewers_after == 0, f"{viewers_now} -> {viewers_after}")
    snap = s.get(base + "/api/snapshot")
    check("snapshot picture works", snap.status_code == 200 and snap.content[:2] == b"\xff\xd8")
    # camera failure: bad camera + no test video -> error status and NO new events
    s.delete(base + "/api/settings/fallback-video")
    s.put(base + "/api/settings", json={"camera_url": "rtsp://127.0.0.1:9/none"})
    t0 = time.time()
    while time.time() - t0 < 40 and s.get("%s/api/camera/status" % base).json()["status"] != "error": time.sleep(1)
    st = s.get(base + "/api/camera/status").json(); n1 = s.get(base + "/api/events").json()["total"]; time.sleep(5); n2 = s.get(base + "/api/events").json()["total"]
    check("a dead camera shows an error status", st["status"] == "error", st["status"] + " " + st["detail"])
    check("no events are created while the camera is down", n1 == n2, f"{n1} == {n2}")
    d = s.get(base + "/api/dashboard").json()
    check("dashboard reports the camera error", d["camera_status"] == "error")
    import psutil
    try:
        print("server memory: %.0f MB" % (psutil.Process(srv.pid).memory_info().rss / 1e6))
    except Exception:
        pass
finally:
    srv.terminate()
    try: srv.wait(10)
    except Exception: srv.kill()
    print("--- server log (AI lines) ---")
    for line in open(os.path.join(data, "server.log")).read().splitlines():
        if any(k in line for k in ("AI Device", "Vehicle Model", "Plate Model", "OCR Model", "Event #", "Final plate", "ERROR", "Traceback")): print(line)
    shutil.rmtree(data, ignore_errors=True)
print("FAILED:", len(fails)); sys.exit(1 if fails else 0)
