"""VideoPipeline against a stand-in for start_stream.sh: ffmpeg sends H.264 over TCP and waits for one viewer
(like rpicam-vid --listen). The picture is Ultralytics' bus.jpg (people), so YOLO must find persons."""
import os
import socket
import subprocess
import threading
import time

import cv2
import imageio_ffmpeg
import pytest

from gs.video import VideoPipeline
from gs.yolo_engine import default_weights


def free_tcp_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def stream():
    from ultralytics.utils import ASSETS
    port = free_tcp_port()
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-re", "-loop", "1", "-i", str(ASSETS / "bus.jpg"),
           "-vf", "scale=640:480,format=yuv420p", "-r", "30", "-c:v", "libx264", "-preset", "ultrafast",
           "-tune", "zerolatency", "-g", "15", "-t", "40", "-f", "h264", "tcp://127.0.0.1:%d?listen=1" % port]
    p = subprocess.Popen(cmd)
    time.sleep(1.0)
    yield "tcp://127.0.0.1:%d" % port
    p.kill()


def wait_for(cond, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


def test_stream_yolo_record(stream, tmp_path):
    frames, status = [], []
    vp = VideoPipeline(on_frame=lambda: frames.append(vp.latest()[0]), on_status=lambda k, t: status.append((k, t)))
    vp.start(stream)
    try:
        assert wait_for(lambda: len(frames) > 30, 15), status
        assert frames[-1].shape == (480, 640, 3)
        time.sleep(3.0)                      # the first second holds the burst buffered while ffmpeg probes
        assert 20 < vp.stream_fps < 40, vp.stream_fps

        # YOLO on CPU with the RAPTOR model
        vp.set_yolo({"weights": default_weights(), "device": "cpu", "conf": 0.4, "tracker": "botsort.yaml"})
        assert wait_for(lambda: any(k == "yolo" and t.startswith("running") for k, t in status), 60), status
        assert wait_for(lambda: vp.objects > 0, 20), (status, vp.detections)
        names = {d[0] for d in vp.detections}
        assert "person" in names, vp.detections
        assert any(d[2] is not None for d in vp.detections), "tracker IDs expected"

        # recording (with boxes) and screenshot, into a folder with Turkish letters
        out = tmp_path / "kayıtlar_Şevval"
        out.mkdir()
        mp4 = str(out / "test.mp4")
        vp.start_recording(mp4, with_boxes=True)
        time.sleep(3.0)
        vp.stop_recording()
        png = str(out / "shot.png")
        vp.screenshot(png, with_boxes=True)
    finally:
        vp.stop()

    assert os.path.getsize(png) > 10000
    # the MP4 must play back at about the real duration (frames are repeated when YOLO is slower than 30 fps)
    tmp_copy = os.path.join(os.environ.get("TEMP", "."), "raptor_test_copy.mp4")
    with open(mp4, "rb") as src, open(tmp_copy, "wb") as dst:
        dst.write(src.read())
    cap = cv2.VideoCapture(tmp_copy)
    n, fps = cap.get(cv2.CAP_PROP_FRAME_COUNT), cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    os.remove(tmp_copy)
    assert fps == 30 and 2.4 < n / fps < 3.6, (n, fps)
    assert ("record", "Recording saved: %s" % mp4) in status


def test_reconnects_after_stream_restart():
    """start_stream.sh restarts rpicam-vid after a disconnect; the reader must keep retrying."""
    port = free_tcp_port()
    status = []
    vp = VideoPipeline(on_frame=lambda: None, on_status=lambda k, t: status.append(t))
    vp.start("tcp://127.0.0.1:%d" % port)        # nothing listening yet (Windows needs ~2 s to refuse)
    assert wait_for(lambda: any("retrying" in s for s in status), 10), status
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-re", "-f", "lavfi", "-i",
           "testsrc=size=640x480:rate=30", "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
           "-g", "15", "-pix_fmt", "yuv420p", "-t", "20", "-f", "h264", "tcp://127.0.0.1:%d?listen=1" % port]
    p = subprocess.Popen(cmd)
    try:
        assert wait_for(lambda: vp.last_frame_age is not None and vp.last_frame_age < 0.5, 15), status
    finally:
        vp.stop()
        p.kill()
