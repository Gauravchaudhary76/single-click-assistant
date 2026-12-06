import math
import time
from collections import deque
from typing import Deque, Optional, Tuple, Any, List
import cv2
import numpy as np


class UnconsciousMotionDetector:
    """
    Monitors frame-to-frame facial landmark velocity and pixel motion energy
    to detect sustained involuntary/unconscious movement (convulsions, thrashing,
    sudden severe slump) while filtering out brief posture adjustments.
    """

    # Nose tip, outer eye corners, chin
    ANCHOR_INDICES = (1, 33, 263, 152)

    def __init__(
        self,
        enabled: bool = True,
        motion_threshold: float = 42.0,
        sustain_window_sec: float = 2.0,
        min_sustain_sec: float = 1.2,
        trigger_ratio: float = 0.55,
        alert_cooldown_sec: float = 25.0,
    ):
        self.enabled = enabled
        self.motion_threshold = motion_threshold
        self.sustain_window_sec = sustain_window_sec
        self.min_sustain_sec = min_sustain_sec
        self.trigger_ratio = trigger_ratio
        self.alert_cooldown_sec = alert_cooldown_sec

        self.prev_gray: Optional[np.ndarray] = None
        self.prev_centroid: Optional[Tuple[float, float]] = None
        self.prev_timestamp: Optional[float] = None
        self.smoothed_motion_level: float = 0.0
        self.last_alert_time: float = 0.0
        self.history: Deque[Tuple[float, bool]] = deque()

    def configure(self, enabled: Optional[bool] = None, threshold: Optional[float] = None):
        if enabled is not None:
            self.enabled = enabled
        if threshold is not None:
            self.motion_threshold = max(15.0, min(90.0, float(threshold)))

    def reset(self):
        self.prev_gray = None
        self.prev_centroid = None
        self.prev_timestamp = None
        self.smoothed_motion_level = 0.0
        self.history.clear()

    def process_frame(
        self,
        cv_img: np.ndarray,
        landmarks: Optional[List[Any]],
        timestamp: Optional[float] = None,
    ) -> Tuple[float, str, bool]:
        """
        Analyzes current frame & landmarks.
        Returns: (motion_level_0_to_100, motion_status, alert_triggered_now)
        """
        if not self.enabled:
            self.smoothed_motion_level = 0.0
            self.history.clear()
            return 0.0, "Monitoring Off", False

        now = timestamp if timestamp is not None else time.time()
        dt = (now - self.prev_timestamp) if self.prev_timestamp is not None else 0.08
        dt = max(0.02, min(dt, 0.5))

        # 1. Downscaled frame-difference pixel motion energy
        diff_score = 0.0
        try:
            small = cv2.resize(cv_img, (160, 120))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (7, 7), 0)
            if self.prev_gray is not None:
                delta = cv2.absdiff(self.prev_gray, gray)
                changed_pixels = float(np.mean(delta > 22))
                # Ignore uniform auto-exposure/light flickers (>75% of entire frame flipping at once)
                if changed_pixels < 0.75:
                    diff_score = min(100.0, changed_pixels * 360.0)
            self.prev_gray = gray
        except Exception:
            pass

        # 2. Normalized MediaPipe facial landmark displacement velocity
        landmark_score = 0.0
        if landmarks and len(landmarks) > 263:
            pts = [(landmarks[i].x, landmarks[i].y) for i in self.ANCHOR_INDICES]
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)

            p_left = landmarks[33]
            p_right = landmarks[263]
            face_width = math.hypot(p_left.x - p_right.x, p_left.y - p_right.y)
            norm_scale = max(face_width, 0.06)

            if self.prev_centroid is not None:
                disp = math.hypot(cx - self.prev_centroid[0], cy - self.prev_centroid[1])
                norm_velocity = (disp / norm_scale) / dt
                # Normal subtle drift/nod is < 0.4 face-widths/sec (~12 score); rapid shaking > 1.4/sec (~50+)
                landmark_score = min(100.0, norm_velocity * 34.0)

            self.prev_centroid = (cx, cy)
        else:
            # Keep previous centroid briefly cleared so re-appearance doesn't fake a velocity jump
            self.prev_centroid = None

        self.prev_timestamp = now

        # Combine signals: landmark velocity primary when locked, pixel diff fallback during motion blur
        if landmarks:
            raw_motion = max(landmark_score, diff_score * 0.85)
        else:
            raw_motion = diff_score * 0.9

        self.smoothed_motion_level = 0.55 * raw_motion + 0.45 * self.smoothed_motion_level
        motion_level = round(self.smoothed_motion_level, 1)

        # Rolling sustain window evaluation
        is_high = motion_level >= self.motion_threshold
        self.history.append((now, is_high))
        while self.history and (now - self.history[0][0]) > self.sustain_window_sec:
            self.history.popleft()

        alert_triggered = False
        if len(self.history) >= 5:
            span = now - self.history[0][0]
            high_fraction = sum(1 for _, flag in self.history if flag) / len(self.history)
            if span >= self.min_sustain_sec and high_fraction >= self.trigger_ratio:
                if (now - self.last_alert_time) >= self.alert_cooldown_sec:
                    alert_triggered = True
                    self.last_alert_time = now
                    self.history.clear()

        if alert_triggered or (is_high and len(self.history) >= 3 and (sum(1 for _, f in self.history if f) / len(self.history)) >= 0.5):
            status = "UNCONSCIOUS MOVEMENT"
        elif motion_level >= self.motion_threshold * 0.55:
            status = "Active Movement"
        else:
            status = "Calm"

        return motion_level, status, alert_triggered


motion_detector = UnconsciousMotionDetector()
