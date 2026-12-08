import threading
import time
from pathlib import Path
import numpy as np
from .core import HandSample
from .runtime import hand_runtime


class Camera:
    def __init__(self, model: Path, index=0, width=1280, hand='Auto'):
        self.model = model
        self.index = index
        self.width = width
        self.hand = hand
        self.frame = None
        self.sample = None
        self.status = 'Opening camera...'
        self.running = False
        self.lock = threading.Lock()
        self.sequence = 0
        self.captured_at = 0.
        self.threads = []
        self.selected_hand = None
        self.hand_seen_at = 0.

    def choose_hand(self, labels, now):
        if self.hand != 'Auto':
            return labels.index(self.hand) if self.hand in labels else None
        if self.selected_hand in labels:
            self.hand_seen_at = now
            return labels.index(self.selected_hand)
        if self.selected_hand is not None and now - self.hand_seen_at < .35:
            return None
        if labels:
            self.selected_hand = labels[0]
            self.hand_seen_at = now
            return 0
        return None

    def start(self):
        self.running = True
        self.threads = [threading.Thread(target=fn, daemon=True) for fn in (self._capture, self._track)]
        for thread in self.threads:
            thread.start()

    def stop(self):
        self.running = False
        for thread in self.threads:
            thread.join(timeout=2)

    def snapshot(self):
        with self.lock:
            return self.frame, self.sequence, self.sample, self.status, self.captured_at

    def _capture(self):
        import cv2
        cap = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap.release()
            cap = cv2.VideoCapture(self.index, cv2.CAP_MSMF)
        try:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.width * 9 // 16)
            cap.set(cv2.CAP_PROP_FPS, 30)
            while self.running:
                ok, frame = cap.read()
                if not ok:
                    with self.lock:
                        self.status = 'Camera unavailable. Press R to retry.'
                        self.sample = None
                        self.frame = None
                    return
                frame = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)
                with self.lock:
                    self.frame = frame
                    self.sequence += 1
                    self.captured_at = time.monotonic()
        finally:
            cap.release()

    def _track(self):
        try:
            import cv2
            mp = hand_runtime()
            options = mp.tasks.vision.HandLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(self.model)),
                running_mode=mp.tasks.vision.RunningMode.VIDEO, num_hands=2,
                min_hand_detection_confidence=.6, min_tracking_confidence=.6)
            with mp.tasks.vision.HandLandmarker.create_from_options(options) as detector:
                last = -1
                last_ms = -1
                while self.running:
                    frame, seq, _, _, captured_at = self.snapshot()
                    if frame is None or seq == last:
                        time.sleep(.01)
                        continue
                    last = seq
                    small = cv2.resize(frame, (640, 360))
                    stamp = max(last_ms + 1, int(captured_at * 1000))
                    last_ms = stamp
                    result = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=small), stamp)
                    sample = None
                    labels = [label[0].category_name for label in result.handedness]
                    selected = self.choose_hand(labels, time.monotonic())
                    if selected is not None:
                        points = result.hand_landmarks[selected]
                        def distance(a, b):
                            return float(np.linalg.norm([(a.x-b.x)*640, (a.y-b.y)*360]))
                        ratio = distance(points[4], points[8]) / max(distance(points[5], points[17]), 1)
                        sample = HandSample(captured_at, points[8].x, points[8].y, ratio,
                                            labels[selected],tuple((p.x,p.y) for p in points))
                    with self.lock:
                        self.sample = sample
                        if sample:
                            self.status = f'{sample.hand} hand tracked'
                        elif labels and self.hand != 'Auto':
                            self.status = f'Show your {self.hand.lower()} hand.'
                        else:
                            self.status = 'Show an open hand to the camera' if self.hand=='Auto' else f'Show your {self.hand.lower()} hand'
        except Exception as exc:
            with self.lock:
                self.status = f'Hand tracking unavailable: {exc}'
                self.sample = None
