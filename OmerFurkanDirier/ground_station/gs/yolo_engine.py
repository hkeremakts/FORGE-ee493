"""YOLO detection + tracking (Ultralytics), same settings as Kerem's demo.py: model.track, BoT-SORT, conf 0.4.

Imported lazily in the video thread, because loading PyTorch takes a few seconds.
"""
import os

from . import resource_path

DEFAULT_WEIGHTS_NAME = "raptor_yolo26s_round4.pt"


def default_weights():
    """The model shipped with the app, else Kerem's file in the repo (when run from source)."""
    candidates = [
        resource_path("weights", DEFAULT_WEIGHTS_NAME),
        os.path.join(os.path.dirname(resource_path()), "..", "HuseyinKeremAktas", "raptor-detection", "weights",
                     DEFAULT_WEIGHTS_NAME),
    ]
    for c in candidates:
        if os.path.exists(c):
            return os.path.abspath(c)
    return candidates[0]


class YoloEngine:
    def __init__(self, weights, device_pref="auto", conf=0.4, tracker="botsort.yaml"):
        os.environ.setdefault("YOLO_OFFLINE", "true")     # no update checks or downloads at runtime
        os.environ.setdefault("YOLO_VERBOSE", "false")
        import numpy as np
        import torch
        from ultralytics import YOLO

        weights = weights or default_weights()
        if not os.path.exists(weights):
            raise FileNotFoundError("Weights file not found: %s" % weights)
        cuda = torch.cuda.is_available()
        if device_pref == "gpu" and not cuda:
            raise RuntimeError("No usable NVIDIA GPU (torch.cuda.is_available() is False). Choose Auto or CPU.")
        use_gpu = cuda and device_pref != "cpu"
        self.device = 0 if use_gpu else "cpu"
        self.device_name = ("GPU: " + torch.cuda.get_device_name(0)) if use_gpu else "CPU"
        if not use_gpu and device_pref == "auto":
            self.device_name += " (no NVIDIA GPU found)"
        self.weights = weights
        self.conf = conf
        self.tracker = tracker
        self.model = YOLO(weights)
        self.names = self.model.names
        # warm-up, so the first real frame is not slow
        self.model.predict(np.zeros((480, 640, 3), dtype=np.uint8), device=self.device, verbose=False)

    def process(self, frame):
        """(annotated frame, number of objects, inference ms, [(class name, conf, track id)])."""
        r = self.model.track(frame, persist=True, conf=self.conf, tracker=self.tracker, device=self.device,
                             verbose=False)[0]
        dets = []
        if r.boxes is not None and len(r.boxes):
            ids = r.boxes.id.int().tolist() if r.boxes.id is not None else [None] * len(r.boxes)
            for c, p, i in zip(r.boxes.cls.int().tolist(), r.boxes.conf.tolist(), ids):
                dets.append((self.names.get(c, str(c)), p, i))
        return r.plot(), len(dets), r.speed.get("inference", 0.0), dets
