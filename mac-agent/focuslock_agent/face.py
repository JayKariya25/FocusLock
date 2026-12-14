"""On-device face presence. PRIVACY: a frame exists only as a local variable inside
`FaceSampler.sample()`; it is analysed in memory and dropped. Frames are never written to
disk, logged, encoded, or sent anywhere — the only output is a boolean.
"""

import hashlib
import logging
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

from focuslock_agent.config import FACE_MODEL, FACE_MODEL_SHA256

log = logging.getLogger(__name__)

WARMUP_SECONDS = 1.0  # auto-exposure: the first frames after opening are dark
IDLE_RELEASE = timedelta(seconds=30)


class FaceDetector:
    def __init__(self, model_path: Path = FACE_MODEL, min_confidence: float = 0.5) -> None:
        data = model_path.read_bytes()
        if hashlib.sha256(data).hexdigest() != FACE_MODEL_SHA256:
            raise RuntimeError(f"Face model checksum mismatch: {model_path}")
        options = vision.FaceDetectorOptions(
            base_options=BaseOptions(model_asset_buffer=data),
            min_detection_confidence=min_confidence,
        )
        self._detector = vision.FaceDetector.create_from_options(options)

    def has_face(self, bgr) -> bool:
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        result = self._detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        return bool(result.detections)

    def close(self) -> None:
        self._detector.close()


class Camera:
    def __init__(self, index: int | None = None) -> None:
        self.index = index if index is not None else int(os.environ.get("FOCUSLOCK_CAMERA", 0))
        self._cap: cv2.VideoCapture | None = None

    @property
    def is_open(self) -> bool:
        return self._cap is not None

    def open(self) -> bool:
        cap = cv2.VideoCapture(self.index, cv2.CAP_AVFOUNDATION)
        if not cap.isOpened():
            cap.release()
            return False
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        deadline = time.monotonic() + WARMUP_SECONDS
        while time.monotonic() < deadline:
            cap.read()
        self._cap = cap
        return True

    def read(self):
        if self._cap is None:
            return None
        self._cap.grab()  # drop a possibly stale buffered frame
        ok, frame = self._cap.read()
        return frame if ok else None

    def release(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None


def camera_authorization() -> str:
    """'granted' | 'denied' | 'restricted' | 'not_determined'."""
    import AVFoundation as AVF

    status = AVF.AVCaptureDevice.authorizationStatusForMediaType_(AVF.AVMediaTypeVideo)
    return {
        AVF.AVAuthorizationStatusAuthorized: "granted",
        AVF.AVAuthorizationStatusDenied: "denied",
        AVF.AVAuthorizationStatusRestricted: "restricted",
    }.get(status, "not_determined")


def request_camera_access() -> None:
    import AVFoundation as AVF

    AVF.AVCaptureDevice.requestAccessForMediaType_completionHandler_(
        AVF.AVMediaTypeVideo, lambda granted: log.info("Camera access granted: %s", granted)
    )


class FaceSampler:
    """Opens the camera only while it's needed and releases it after 30 s without use."""

    def __init__(self, detector: FaceDetector | None = None, camera: Camera | None = None) -> None:
        self._detector = detector
        self._camera = camera or Camera()
        self._last_used: datetime | None = None
        self.error: str | None = None

    def sample(self, now: datetime) -> bool | None:
        """True/False = face present; None = camera unavailable (counts as no face)."""
        self._last_used = now
        if not self._camera.is_open and not self._open():
            return None
        frame = self._camera.read()
        if frame is None:
            self.error = "Camera returned no image"
            self._camera.release()
            return None
        try:
            return self._detector.has_face(frame)
        finally:
            del frame  # never kept beyond this call

    def idle(self, now: datetime, force: bool = False) -> None:
        if not self._camera.is_open:
            return
        if force or self._last_used is None or now - self._last_used >= IDLE_RELEASE:
            self._camera.release()

    def close(self) -> None:
        self._camera.release()
        if self._detector is not None:
            self._detector.close()

    def _open(self) -> bool:
        auth = camera_authorization()
        if auth == "not_determined":
            request_camera_access()
            self.error = "Waiting for camera permission"
            return False
        if auth != "granted":
            self.error = "Camera access denied — see Check permissions"
            return False
        if self._detector is None:
            self._detector = FaceDetector()
        if not self._camera.open():
            self.error = "Camera couldn't be opened (in use by another app?)"
            return False
        self.error = None
        return True
