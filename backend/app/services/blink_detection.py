import base64
import math
import time
from collections import deque
from pathlib import Path
from typing import Optional, Dict, Any, List, Deque, Tuple
import cv2
import numpy as np

import mediapipe as mp
from app.services.gesture_classifier import gesture_classifier
from app.services.motion_detector import motion_detector

MODEL_PATH = Path(__file__).resolve().parent.parent / "models_data" / "face_landmarker.task"

# MediaPipe 478-landmark indices:
# Standard 6-point contour preview for UI polygon rendering [p1, p2, p3, p4, p5, p6]
LEFT_EYE_INDICES = [33, 160, 158, 133, 153, 144]
RIGHT_EYE_INDICES = [362, 385, 387, 263, 373, 380]

# Extended 8-point landmarks adding the central upper/lower eyelid chord
# (Dewi et al., PeerJ CS 2022 Modified Multi-Chord EAR + 3D head-pose invariance)
LEFT_EYE_CHORDS = ((33, 133), ((160, 144), (159, 145), (158, 153)))
RIGHT_EYE_CHORDS = ((362, 263), ((385, 380), (386, 374), (387, 373)))


class OneEuroFilter:
    """
    Adaptive speed-dependent low-pass filter (Casiez et al., CHI 2012).
    Suppresses landmark jitter when eyes are steady while eliminating lag
    during fast blink closure/reopening edges so millisecond timing remains exact.
    """

    def __init__(self, min_cutoff: float = 1.4, beta: float = 0.08, d_cutoff: float = 1.0):
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self.x_prev: Optional[float] = None
        self.dx_prev: float = 0.0
        self.t_prev: Optional[float] = None

    @staticmethod
    def _smoothing_factor(t_e: float, cutoff: float) -> float:
        r = 2.0 * math.pi * cutoff * t_e
        return r / (r + 1.0)

    def reset(self):
        self.x_prev = None
        self.dx_prev = 0.0
        self.t_prev = None

    def __call__(self, x: float, t: Optional[float] = None) -> float:
        now = t if t is not None else time.time()
        if self.x_prev is None or self.t_prev is None:
            self.x_prev = x
            self.t_prev = now
            self.dx_prev = 0.0
            return x

        t_e = max(1e-3, min(now - self.t_prev, 0.5))
        a_d = self._smoothing_factor(t_e, self.d_cutoff)
        dx = (x - self.x_prev) / t_e
        dx_hat = a_d * dx + (1.0 - a_d) * self.dx_prev

        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        a = self._smoothing_factor(t_e, cutoff)
        x_hat = a * x + (1.0 - a) * self.x_prev

        self.x_prev = x_hat
        self.dx_prev = dx_hat
        self.t_prev = now
        return x_hat


def _euclidean_dist_3d(p1: Tuple[float, float, float], p2: Tuple[float, float, float]) -> float:
    return math.sqrt((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2 + (p1[2] - p2[2]) ** 2)


def _lm_to_3d(lm, img_w: int, img_h: int) -> Tuple[float, float, float]:
    # MediaPipe FaceLandmarker normalizes z with the same scale as x (image width)
    z = getattr(lm, "z", 0.0) or 0.0
    return (lm.x * img_w, lm.y * img_h, z * img_w)


def calculate_ear(landmarks, indices, img_w: int, img_h: int) -> float:
    """
    Computes 3D Eye Aspect Ratio (Soukupova & Cech 2016 extended to 3D + 3-chord Modified EAR).
    """
    if len(indices) == 6:
        pts = [_lm_to_3d(landmarks[idx], img_w, img_h) for idx in indices]
        p1, p2, p3, p4, p5, p6 = pts
        v1 = _euclidean_dist_3d(p2, p6)
        v2 = _euclidean_dist_3d(p3, p5)
        h = _euclidean_dist_3d(p1, p4)
        if h < 1e-6:
            return 0.0
        return (v1 + v2) / (2.0 * h)
    return 0.0


def calculate_modified_ear_3d(landmarks, chord_spec, img_w: int, img_h: int) -> float:
    """
    Dewi et al. (2022) multi-chord Modified EAR using 3 vertical eyelid chords
    plus 3D depth coordinates for head-pose invariance.
    """
    (h_left, h_right), v_pairs = chord_spec
    p_l = _lm_to_3d(landmarks[h_left], img_w, img_h)
    p_r = _lm_to_3d(landmarks[h_right], img_w, img_h)
    h_dist = _euclidean_dist_3d(p_l, p_r)
    if h_dist < 1e-6:
        return 0.0

    v_sum = 0.0
    for top_idx, bot_idx in v_pairs:
        p_top = _lm_to_3d(landmarks[top_idx], img_w, img_h)
        p_bot = _lm_to_3d(landmarks[bot_idx], img_w, img_h)
        v_sum += _euclidean_dist_3d(p_top, p_bot)

    return v_sum / (float(len(v_pairs)) * h_dist)


class BlinkDetectionService:
    def __init__(self):
        self.landmarker = None
        self.ear_threshold = 0.22
        self.ear_filter = OneEuroFilter(min_cutoff=1.4, beta=0.08, d_cutoff=1.0)
        self.open_ear_samples: Deque[float] = deque(maxlen=60)
        self.learned_open_baseline: float = 0.30
        self.adaptive_threshold: float = 0.22
        self.last_blink_confidence: float = 0.0
        self.is_initialized = False
        self.init_error = None
        self.calibration_samples: List[float] = []
        self._init_landmarker()

    def _init_landmarker(self):
        try:
            if not MODEL_PATH.exists():
                self.init_error = f"Model file not found at {MODEL_PATH}"
                return

            BaseOptions = mp.tasks.BaseOptions
            FaceLandmarker = mp.tasks.vision.FaceLandmarker
            FaceLandmarkerOptions = mp.tasks.vision.FaceLandmarkerOptions
            VisionRunningMode = mp.tasks.vision.RunningMode

            options = FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(MODEL_PATH)),
                running_mode=VisionRunningMode.IMAGE,
                output_face_blendshapes=True,
                num_faces=1
            )
            self.landmarker = FaceLandmarker.create_from_options(options)
            self.is_initialized = True
        except Exception as e:
            self.init_error = str(e)
            self.is_initialized = False

    def set_ear_threshold(self, threshold: float):
        self.ear_threshold = max(0.10, min(0.40, threshold))

    def set_motion_config(self, enabled: Optional[bool] = None, threshold: Optional[float] = None):
        motion_detector.configure(enabled=enabled, threshold=threshold)

    def evaluate_closure(
        self,
        left_ear: float,
        right_ear: float,
        filtered_ear: float,
        blend_left: Optional[float] = None,
        blend_right: Optional[float] = None,
        look_down_score: float = 0.0,
        currently_closed: bool = False,
    ) -> Tuple[bool, float, float, float]:
        """
        Research-backed multi-cue blink classifier:
          1. Updates adaptive per-user open-eye baseline (Dewi et al., PeerJ CS 2022).
          2. Computes personalized effective threshold blended with configured threshold.
          3. Fuses 3D Modified EAR + Bilateral Symmetry + Neural Blendshape + Gaze-Pitch Guard.
          4. Applies dual-threshold Schmitt Trigger hysteresis to prevent boundary chatter.
        Returns: (eyes_closed, confidence_0_to_1, adaptive_threshold, learned_open_baseline)
        """
        neural_available = (blend_left is not None and blend_right is not None)
        neural_blink = ((blend_left + blend_right) / 2.0) if neural_available else 0.0

        # Update adaptive open-eye baseline only during steady open-eye frames
        is_confident_open = (
            filtered_ear >= 0.17
            and (not neural_available or neural_blink < 0.22)
            and look_down_score < 0.45
            and not currently_closed
        )
        if is_confident_open:
            self.open_ear_samples.append(filtered_ear)
            if len(self.open_ear_samples) >= 5:
                sorted_vals = sorted(self.open_ear_samples)
                p75_idx = int(0.75 * (len(sorted_vals) - 1))
                self.learned_open_baseline = round(sorted_vals[p75_idx], 4)

        # Personalized adaptive threshold ~70% of user's open-eye baseline (clamped safely)
        raw_adaptive = max(0.16, min(0.30, 0.70 * self.learned_open_baseline))
        if len(self.open_ear_samples) >= 8:
            effective_close = 0.40 * self.ear_threshold + 0.60 * raw_adaptive
        else:
            effective_close = self.ear_threshold

        self.adaptive_threshold = round(effective_close, 4)

        # Geometric closure score (0.5 exactly at threshold, approaches 1.0 when below threshold)
        geo_score = max(0.0, min(1.0, 0.5 + 0.5 * ((effective_close - filtered_ear) / 0.045)))

        # Bilateral symmetry guard: if one eye is wide open (> threshold + 0.055), prevent lateral head-turn false positives
        if max(left_ear, right_ear) > (effective_close + 0.055) and abs(left_ear - right_ear) > 0.07:
            geo_score *= 0.55

        # Gaze-pitch guard: looking downward lowers 2D/3D EAR slightly without true eyelid closure
        if look_down_score > 0.52 and neural_available and neural_blink < 0.35:
            geo_score *= 0.65

        if neural_available:
            confidence = max(0.0, min(1.0, 0.55 * geo_score + 0.45 * neural_blink))
        else:
            confidence = geo_score

        self.last_blink_confidence = round(confidence, 3)

        # Dual-threshold Schmitt Trigger Hysteresis
        if currently_closed:
            # Stay closed until confidence drops cleanly below 0.38 AND EAR recovers slightly
            eyes_closed = (confidence >= 0.38) or (filtered_ear < effective_close + 0.015)
        else:
            # Enter closure on strong fused confidence OR crisp geometric drop
            eyes_closed = (confidence >= 0.55) or (filtered_ear < effective_close - 0.012)

        return eyes_closed, round(confidence, 3), round(effective_close, 3), round(self.learned_open_baseline, 3)

    def process_frame_data(self, b64_frame: str) -> Dict[str, Any]:
        """
        Decodes base64 image from frontend webcam, applies adaptive low-light enhancement,
        extracts 3D Modified EAR + neural blendshapes, filters via One Euro Filter,
        and runs gesture state machine + involuntary motion detector.
        """
        now = time.time()

        # Decode base64 frame
        try:
            if "," in b64_frame:
                b64_frame = b64_frame.split(",", 1)[1]
            img_bytes = base64.b64decode(b64_frame)
            np_arr = np.frombuffer(img_bytes, np.uint8)
            cv_img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
            if cv_img is None:
                return self._fallback_response("Failed to decode image frame")
        except Exception as e:
            return self._fallback_response(f"Image decode error: {e}")

        # CLAHE low-light enhancement when average luminance < 100
        try:
            gray_check = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
            if np.mean(gray_check) < 100:
                lab = cv2.cvtColor(cv_img, cv2.COLOR_BGR2LAB)
                l, a, b = cv2.split(lab)
                clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
                cl = clahe.apply(l)
                enhanced_lab = cv2.merge((cl, a, b))
                cv_img = cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)
        except Exception:
            pass

        h, w, _ = cv_img.shape
        rgb_img = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)

        if not self.is_initialized or self.landmarker is None:
            return self._process_opencv_cascade(cv_img, now)

        try:
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_img)
            result = self.landmarker.detect(mp_image)

            if not result.face_landmarks:
                self.ear_filter.reset()
                motion_level, motion_status, motion_alert = motion_detector.process_frame(cv_img, None, timestamp=now)
                return {
                    "face_detected": False,
                    "left_ear": 0.0,
                    "right_ear": 0.0,
                    "avg_ear": 0.0,
                    "eye_status": "No Face Detected",
                    "blink_count": gesture_classifier.blink_count,
                    "gesture_detected": None,
                    "gesture_description": None,
                    "current_closure_ms": round(gesture_classifier.current_closure_ms, 0),
                    "standby_mode": gesture_classifier.standby_mode,
                    "motion_level": motion_level,
                    "motion_status": motion_status,
                    "unconscious_movement_alert": motion_alert,
                    "ear_baseline": round(self.learned_open_baseline, 3),
                    "adaptive_threshold": round(self.adaptive_threshold, 3),
                    "blink_confidence": 0.0,
                    "landmarks_preview": []
                }

            landmarks = result.face_landmarks[0]
            motion_level, motion_status, motion_alert = motion_detector.process_frame(cv_img, landmarks, timestamp=now)

            # 3D 3-chord Modified EAR for both eyes
            left_ear = calculate_modified_ear_3d(landmarks, LEFT_EYE_CHORDS, w, h)
            right_ear = calculate_modified_ear_3d(landmarks, RIGHT_EYE_CHORDS, w, h)
            raw_avg_ear = (left_ear + right_ear) / 2.0

            # Speed-adaptive One Euro Filter smoothing
            avg_ear = self.ear_filter(raw_avg_ear, t=now)

            # Extract neural blendshapes for blink & downward-gaze disambiguation
            blend_l: Optional[float] = None
            blend_r: Optional[float] = None
            look_down_score = 0.0
            if result.face_blendshapes and len(result.face_blendshapes) > 0:
                shapes = {b.category_name: b.score for b in result.face_blendshapes[0]}
                blend_l = shapes.get("eyeBlinkLeft", 0.0)
                blend_r = shapes.get("eyeBlinkRight", 0.0)
                look_down_score = (shapes.get("eyeLookDownLeft", 0.0) + shapes.get("eyeLookDownRight", 0.0)) / 2.0

            currently_closed = (gesture_classifier.state == "CLOSURE_ACTIVE")
            eyes_closed, confidence, eff_thresh, open_baseline = self.evaluate_closure(
                left_ear=left_ear,
                right_ear=right_ear,
                filtered_ear=avg_ear,
                blend_left=blend_l,
                blend_right=blend_r,
                look_down_score=look_down_score,
                currently_closed=currently_closed,
            )

            eye_status, gesture, duration_ms = gesture_classifier.process_eye_state(eyes_closed, timestamp=now)

            gesture_desc = None
            if gesture == "START_ASSISTANT":
                gesture_desc = "Double Blink -> Assistant Started"
            elif gesture == "NEXT":
                gesture_desc = f"Short Blink ({int(duration_ms)}ms) -> Move to Next Menu Item"
            elif gesture == "SELECT":
                gesture_desc = f"Medium Blink ({int(duration_ms)}ms) -> Select Item"
            elif gesture == "CANCEL":
                gesture_desc = f"Long Blink ({int(duration_ms)}ms) -> Go Back / Cancel"

            # Sample subset of eye landmarks for frontend visualization canvas
            preview_pts = []
            for idx in LEFT_EYE_INDICES + RIGHT_EYE_INDICES:
                lm = landmarks[idx]
                preview_pts.append([round(lm.x, 3), round(lm.y, 3)])

            return {
                "face_detected": True,
                "left_ear": round(left_ear, 3),
                "right_ear": round(right_ear, 3),
                "avg_ear": round(avg_ear, 3),
                "eye_status": eye_status,
                "blink_count": gesture_classifier.blink_count,
                "gesture_detected": gesture,
                "gesture_description": gesture_desc,
                "duration_ms": round(duration_ms, 1),
                "current_closure_ms": round(gesture_classifier.current_closure_ms, 0),
                "standby_mode": gesture_classifier.standby_mode,
                "motion_level": motion_level,
                "motion_status": motion_status,
                "unconscious_movement_alert": motion_alert,
                "ear_baseline": open_baseline,
                "adaptive_threshold": eff_thresh,
                "blink_confidence": confidence,
                "landmarks_preview": preview_pts
            }

        except Exception as e:
            return self._fallback_response(f"Landmark detection error: {e}")

    def _process_opencv_cascade(self, cv_img, now: float) -> Dict[str, Any]:
        """Resilient fallback using OpenCV's built-in cascades"""
        gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        eye_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_eye.xml')

        faces = face_cascade.detectMultiScale(gray, 1.3, 5)
        motion_level, motion_status, motion_alert = motion_detector.process_frame(cv_img, None, timestamp=now)
        if len(faces) == 0:
            return {
                "face_detected": False,
                "left_ear": 0.0,
                "right_ear": 0.0,
                "avg_ear": 0.0,
                "eye_status": "No Face Detected",
                "blink_count": gesture_classifier.blink_count,
                "gesture_detected": None,
                "gesture_description": None,
                "current_closure_ms": round(gesture_classifier.current_closure_ms, 0),
                "standby_mode": gesture_classifier.standby_mode,
                "motion_level": motion_level,
                "motion_status": motion_status,
                "unconscious_movement_alert": motion_alert,
                "ear_baseline": round(self.learned_open_baseline, 3),
                "adaptive_threshold": round(self.adaptive_threshold, 3),
                "blink_confidence": 0.0,
                "landmarks_preview": []
            }

        (x, y, w, h) = faces[0]
        roi_gray = gray[y:y + int(h * 0.6), x:x + w]
        eyes = eye_cascade.detectMultiScale(roi_gray, 1.1, 3)

        eyes_closed = (len(eyes) == 0)
        est_ear = 0.15 if eyes_closed else 0.30

        eye_status, gesture, duration_ms = gesture_classifier.process_eye_state(eyes_closed, timestamp=now)

        return {
            "face_detected": True,
            "left_ear": est_ear,
            "right_ear": est_ear,
            "avg_ear": est_ear,
            "eye_status": eye_status,
            "blink_count": gesture_classifier.blink_count,
            "gesture_detected": gesture,
            "gesture_description": f"Cascade Gesture: {gesture}" if gesture else None,
            "current_closure_ms": round(gesture_classifier.current_closure_ms, 0),
            "standby_mode": gesture_classifier.standby_mode,
            "motion_level": motion_level,
            "motion_status": motion_status,
            "unconscious_movement_alert": motion_alert,
            "ear_baseline": round(self.learned_open_baseline, 3),
            "adaptive_threshold": round(self.adaptive_threshold, 3),
            "blink_confidence": 0.85 if eyes_closed else 0.05,
            "landmarks_preview": []
        }

    def _fallback_response(self, error_msg: str) -> Dict[str, Any]:
        return {
            "face_detected": False,
            "left_ear": 0.0,
            "right_ear": 0.0,
            "avg_ear": 0.0,
            "eye_status": "Error",
            "blink_count": gesture_classifier.blink_count,
            "gesture_detected": None,
            "gesture_description": error_msg,
            "current_closure_ms": round(gesture_classifier.current_closure_ms, 0),
            "standby_mode": gesture_classifier.standby_mode,
            "motion_level": 0.0,
            "motion_status": "Calm",
            "unconscious_movement_alert": False,
            "ear_baseline": round(self.learned_open_baseline, 3),
            "adaptive_threshold": round(self.adaptive_threshold, 3),
            "blink_confidence": 0.0,
            "landmarks_preview": []
        }


blink_detector = BlinkDetectionService()
