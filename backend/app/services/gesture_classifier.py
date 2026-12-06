import time
from typing import Optional, Tuple, List

class EyeBlinkStateMachine:
    """
    Mealy / Moore Finite State Machine for classifying intentional eye gestures.
    States:
      - IDLE (Eyes open, waiting)
      - CLOSURE_ACTIVE (Eyes currently closed, tracking duration)
      - COOLDOWN (Neutral refractory period preventing duplicate triggers)

    Modes:
      - standby_mode = True: Single blinks are safely ignored; only a distinct Double Blink
        (2 intentional quick blinks within 1.5s) wakes the assistant ("START_ASSISTANT").
      - standby_mode = False (Slide Control Logic):
          * Short blink  (150-650ms)   -> "NEXT"   (Move to next menu item)
          * Medium blink (651-2200ms)  -> "SELECT" (Select the item)
          * Long blink   (3000ms / 3s) -> "CANCEL" (Go back / cancel)
    """

    def __init__(
        self,
        short_min_ms: int = 150,
        short_max_ms: int = 650,
        medium_min_ms: int = 700,
        medium_max_ms: int = 2200,
        long_min_ms: int = 3000,
        debounce_ms: int = 400,
        standby_mode: bool = False,
    ):
        self.short_min_ms = short_min_ms
        self.short_max_ms = short_max_ms
        self.medium_min_ms = medium_min_ms
        self.medium_max_ms = medium_max_ms
        self.long_min_ms = long_min_ms
        self.debounce_ms = debounce_ms
        self.standby_mode = standby_mode

        self.state = "IDLE"
        self.closed_start_time: Optional[float] = None
        self.last_trigger_time: float = 0.0
        self.blink_count: int = 0
        self.last_gesture: Optional[str] = None
        self.last_gesture_duration_ms: float = 0.0
        self.current_closure_ms: float = 0.0
        self.wake_blink_times: List[float] = []

    def set_standby(self, standby: bool):
        self.standby_mode = bool(standby)
        self.wake_blink_times.clear()
        self.current_closure_ms = 0.0
        self.closed_start_time = None
        self.state = "IDLE"

    def update_thresholds(
        self,
        short_min_ms: Optional[int] = None,
        short_max_ms: Optional[int] = None,
        medium_min_ms: Optional[int] = None,
        medium_max_ms: Optional[int] = None,
        long_min_ms: Optional[int] = None,
        debounce_ms: Optional[int] = None
    ):
        if short_min_ms is not None: self.short_min_ms = short_min_ms
        if short_max_ms is not None: self.short_max_ms = short_max_ms
        if medium_min_ms is not None: self.medium_min_ms = medium_min_ms
        if medium_max_ms is not None: self.medium_max_ms = medium_max_ms
        if long_min_ms is not None: self.long_min_ms = long_min_ms
        if debounce_ms is not None: self.debounce_ms = debounce_ms

    def process_eye_state(self, eyes_closed: bool, timestamp: Optional[float] = None) -> Tuple[str, Optional[str], float]:
        """
        Processes instantaneous eye state.
        Returns: (eye_status, gesture_detected, closure_duration_ms)
        gesture_detected can be "NEXT", "SELECT", "CANCEL", "START_ASSISTANT", or None.
        """
        now = timestamp if timestamp is not None else time.time()
        gesture = None
        duration_ms = 0.0
        status = "Eyes Closed" if eyes_closed else "Eyes Open"

        # Check if in cooldown
        time_since_trigger_ms = (now - self.last_trigger_time) * 1000.0
        if self.state == "COOLDOWN":
            self.current_closure_ms = 0.0
            if time_since_trigger_ms >= self.debounce_ms:
                self.state = "IDLE"
            else:
                return status, None, 0.0

        if self.state == "IDLE":
            if eyes_closed:
                self.state = "CLOSURE_ACTIVE"
                self.closed_start_time = now
                self.current_closure_ms = 0.0
            else:
                self.current_closure_ms = 0.0
            return status, None, 0.0

        elif self.state == "CLOSURE_ACTIVE":
            if self.closed_start_time is None:
                self.closed_start_time = now

            current_duration_ms = (now - self.closed_start_time) * 1000.0

            # Early trigger for long blink (3s: Go back / cancel) once threshold is crossed
            if eyes_closed:
                self.current_closure_ms = current_duration_ms
                if not self.standby_mode and current_duration_ms >= self.long_min_ms:
                    self.blink_count += 1
                    gesture = "CANCEL"
                    duration_ms = current_duration_ms
                    self.last_gesture = gesture
                    self.last_gesture_duration_ms = duration_ms
                    self.last_trigger_time = now
                    self.state = "COOLDOWN"
                    self.closed_start_time = None
                    self.current_closure_ms = 0.0
                    return "Blink Detected", gesture, duration_ms

            # Eye reopened
            if not eyes_closed:
                duration_ms = current_duration_ms
                self.closed_start_time = None
                self.current_closure_ms = 0.0
                self.blink_count += 1

                # STANDBY MODE: Require a deliberate Double Blink within 1.5s to wake/start assistant
                if self.standby_mode:
                    wake_min_ms = min(self.short_min_ms, 100)
                    if wake_min_ms <= duration_ms <= self.short_max_ms:
                        self.wake_blink_times = [t for t in self.wake_blink_times if (now - t) <= 1.5]
                        if not self.wake_blink_times or (now - self.wake_blink_times[-1]) >= 0.08:
                            self.wake_blink_times.append(now)

                        if len(self.wake_blink_times) >= 2:
                            self.wake_blink_times.clear()
                            self.standby_mode = False
                            gesture = "START_ASSISTANT"
                            self.last_gesture = gesture
                            self.last_gesture_duration_ms = duration_ms
                            self.last_trigger_time = now
                            self.state = "COOLDOWN"
                            return "Blink Detected", gesture, duration_ms
                    else:
                        self.wake_blink_times.clear()

                    self.state = "IDLE"
                    return "Eyes Open", None, duration_ms

                # ACTIVE MODE: Short blink -> NEXT, Medium blink -> SELECT, Long blink (3s) -> CANCEL
                effective_med_min = min(self.medium_min_ms, self.short_max_ms + 1)

                if self.short_min_ms <= duration_ms <= self.short_max_ms:
                    gesture = "NEXT"
                elif effective_med_min <= duration_ms <= self.medium_max_ms:
                    gesture = "SELECT"
                elif duration_ms >= self.long_min_ms:
                    gesture = "CANCEL"
                else:
                    # Brief natural twitch (< short_min_ms) or safety buffer before 3s long blink
                    gesture = None

                if gesture:
                    self.last_gesture = gesture
                    self.last_gesture_duration_ms = duration_ms
                    self.last_trigger_time = now
                    self.state = "COOLDOWN"
                else:
                    self.state = "IDLE"

                return "Blink Detected" if gesture else "Eyes Open", gesture, duration_ms

        return status, None, 0.0


gesture_classifier = EyeBlinkStateMachine()
