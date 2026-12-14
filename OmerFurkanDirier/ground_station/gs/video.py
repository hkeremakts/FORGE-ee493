"""Camera stream from the Pi (H.264 over TCP from start_stream.sh) -> optional YOLO -> window, recording.

Two threads, so old frames never pile up (a late frame is useless for driving):
  reader     reads the stream as fast as it arrives and keeps only the newest frame;
  processor  takes the newest frame, runs YOLO if enabled, records, and hands the picture to the window.
"""
import os
import subprocess
import threading
import time
from collections import deque

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "fflags;nobuffer|flags;low_delay")
import cv2  # noqa: E402
import numpy as np  # noqa: E402


class Recorder:
    """MP4 (H.264) writer: frames are piped to ffmpeg. Frames are repeated or skipped so the file plays
    in real time even when frames arrive unevenly (e.g. YOLO slower than the camera)."""
    FPS = 30

    def __init__(self, path, size):
        import imageio_ffmpeg
        self.path = path
        self.size = size
        self.t0 = time.monotonic()
        self.written = 0
        w, h = size
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
               "-s", "%dx%d" % (w, h), "-r", str(self.FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", path]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)

    def write(self, frame):
        if frame.shape[1] != self.size[0] or frame.shape[0] != self.size[1]:
            frame = cv2.resize(frame, self.size)
        due = int((time.monotonic() - self.t0) * self.FPS) + 1
        n = due - self.written
        if n <= 0:
            return
        data = np.ascontiguousarray(frame).tobytes()
        try:
            for _ in range(min(n, self.FPS * 2)):
                self.proc.stdin.write(data)
            self.written = due
        except (BrokenPipeError, OSError):
            pass

    def close(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        err = self.proc.stderr.read().decode(errors="replace").strip() if self.proc.stderr else ""
        return self.proc.returncode, err


def imwrite_unicode(path, frame):
    """cv2.imwrite fails on non-ASCII Windows paths (e.g. user names with Turkish letters)."""
    ok, buf = cv2.imencode(os.path.splitext(path)[1] or ".png", frame)
    if not ok:
        raise IOError("could not encode the image")
    with open(path, "wb") as f:
        f.write(buf.tobytes())


class VideoPipeline:
    def __init__(self, on_frame, on_status):
        """on_frame() is called (from the processor thread) when a new picture is ready: get it with latest().
        on_status(kind, text) for messages: 'stream', 'yolo', 'yolo_error', 'record'."""
        self._on_frame = on_frame
        self._on_status = on_status
        self._url = None
        self._running = False
        self._threads = []
        self._cond = threading.Condition()
        self._raw = None              # newest frame from the stream
        self._raw_id = 0
        self._raw_t = 0.0
        self._out_lock = threading.Lock()
        self._out = None              # (rgb ndarray, raw bgr, annotated bgr)
        self._consumed = True
        # YOLO
        self._yolo_cfg = None         # dict or None (off)
        self._yolo_cfg_changed = False
        self._engine = None
        # recording
        self._rec = None
        self._rec_boxes = True
        self._rec_lock = threading.Lock()
        # stats
        self._stream_times = deque(maxlen=90)
        self._proc_times = deque(maxlen=90)
        self.inference_ms = 0.0
        self.objects = 0
        self.detections = []
        self.device_name = ""
        self.frame_size = None

    # ------------------------------------------------------------ control
    def start(self, url):
        self.stop()
        self._url = url
        self._running = True
        self._threads = [threading.Thread(target=self._reader, name="video-reader", daemon=True),
                         threading.Thread(target=self._processor, name="video-processor", daemon=True)]
        for t in self._threads:
            t.start()

    def stop(self):
        self._running = False
        with self._cond:
            self._cond.notify_all()
        for t in self._threads:
            t.join(timeout=3)
        self._threads = []
        self.stop_recording()
        with self._out_lock:
            self._out = None
        self._raw = None
        self._raw_t = 0.0                    # last_frame_age is None again until a new frame arrives

    @property
    def active(self):
        return self._running

    def set_yolo(self, cfg):
        """cfg = None (off) or dict(weights, device, conf, tracker). Applied in the processor thread."""
        with self._cond:
            self._yolo_cfg = dict(cfg) if cfg else None
            self._yolo_cfg_changed = True
            self._cond.notify_all()

    def set_conf(self, conf):
        """Change the confidence threshold without reloading the model."""
        with self._cond:
            if self._yolo_cfg:
                self._yolo_cfg["conf"] = conf
        if self._engine is not None:
            self._engine.conf = conf

    def latest(self):
        """(RGB image as ndarray, info dict) or (None, None); marks the frame as shown."""
        with self._out_lock:
            self._consumed = True
            if self._out is None:
                return None, None
            return self._out[0], {"inference_ms": self.inference_ms, "objects": self.objects}

    @property
    def stream_fps(self):
        return self._fps(self._stream_times)

    @property
    def processed_fps(self):
        return self._fps(self._proc_times)

    @property
    def last_frame_age(self):
        return time.monotonic() - self._raw_t if self._raw_t else None

    @staticmethod
    def _fps(times):
        """Frames in the last second (the burst of buffered frames at connect does not show as a huge spike)."""
        now = time.monotonic()
        return float(sum(1 for t in times if now - t < 1.0))

    # ------------------------------------------------------------ recording / screenshots
    def start_recording(self, path, with_boxes):
        if self.frame_size is None:
            raise RuntimeError("No video yet.")
        rec = Recorder(path, self.frame_size)
        with self._rec_lock:
            self._rec, self._rec_boxes = rec, with_boxes

    def stop_recording(self):
        with self._rec_lock:
            rec, self._rec = self._rec, None
        if rec:
            code, err = rec.close()
            self._on_status("record", "Recording saved: %s" % rec.path if code == 0
                            else "Recording failed (ffmpeg %s): %s" % (code, err[-200:]))
            return rec.path
        return None

    @property
    def recording(self):
        return self._rec is not None

    def screenshot(self, path, with_boxes):
        with self._out_lock:
            if self._out is None:
                raise RuntimeError("No video yet.")
            frame = self._out[2] if with_boxes else self._out[1]
        imwrite_unicode(path, frame)

    # ------------------------------------------------------------ threads
    def _reader(self):
        while self._running:
            self._on_status("stream", "connecting to %s ..." % self._url)
            cap = cv2.VideoCapture(self._url, cv2.CAP_FFMPEG,
                                   [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 4000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 3000])
            if not cap.isOpened():
                cap.release()
                self._on_status("stream", "no stream yet (is start_stream.sh running?) - retrying")
                self._sleep(1.0)
                continue
            self._on_status("stream", "receiving")
            while self._running:
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                now = time.monotonic()
                self._stream_times.append(now)
                with self._cond:
                    self._raw, self._raw_t = frame, now
                    self._raw_id += 1
                    self._cond.notify_all()
            cap.release()
            if self._running:
                self._on_status("stream", "stream ended - reconnecting")
                self._sleep(0.5)

    def _sleep(self, s):
        end = time.monotonic() + s
        while self._running and time.monotonic() < end:
            time.sleep(0.05)

    def _apply_yolo_cfg(self, cfg):
        self._engine = None
        self.inference_ms, self.objects, self.detections = 0.0, 0, []
        if not cfg:
            self._on_status("yolo", "off")
            return
        self._on_status("yolo", "loading model ...")
        try:
            from .yolo_engine import YoloEngine
            self._engine = YoloEngine(cfg.get("weights"), cfg.get("device", "auto"), cfg.get("conf", 0.4),
                                      cfg.get("tracker", "botsort.yaml"))
            self.device_name = self._engine.device_name
            self._on_status("yolo", "running on " + self.device_name)
        except Exception as e:
            self._engine = None
            self._on_status("yolo_error", "%s: %s" % (type(e).__name__, e))

    def _processor(self):
        last_id = 0
        while self._running:
            with self._cond:
                while self._running and self._raw_id == last_id and not self._yolo_cfg_changed:
                    self._cond.wait(0.5)
                if not self._running:
                    break
                cfg_changed, cfg = self._yolo_cfg_changed, self._yolo_cfg
                self._yolo_cfg_changed = False
                frame, last_id = self._raw, self._raw_id
            if cfg_changed:
                self._apply_yolo_cfg(cfg)
            if frame is None:
                continue
            annotated = frame
            if self._engine is not None:
                try:
                    annotated, self.objects, self.inference_ms, self.detections = self._engine.process(frame)
                except Exception as e:
                    self._engine = None
                    self._on_status("yolo_error", "YOLO stopped: %s: %s" % (type(e).__name__, e))
            self.frame_size = (frame.shape[1], frame.shape[0])
            with self._rec_lock:
                if self._rec:
                    self._rec.write(annotated if self._rec_boxes else frame)
            rgb = cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB)
            self._proc_times.append(time.monotonic())
            with self._out_lock:
                self._out = (rgb, frame, annotated)
                notify = self._consumed
                self._consumed = False
            if notify:
                self._on_frame()
