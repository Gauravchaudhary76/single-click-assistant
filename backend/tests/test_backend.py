import pytest
from fastapi.testclient import TestClient
import time
from app.main import app
from app.database.database import init_db
from app.services.gesture_classifier import EyeBlinkStateMachine

init_db()
client = TestClient(app)

def test_health_check():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert data["database"] == "connected"
    assert data["offline_ready"] is True

def test_request_creation_and_priorities():
    # Water -> LOW
    r1 = client.post("/api/requests", json={"type": "water"})
    assert r1.status_code == 201
    assert r1.json()["priority"] == "LOW"
    assert r1.json()["status"] == "NEW"

    # Pain -> MEDIUM
    r2 = client.post("/api/requests", json={"type": "pain"})
    assert r2.status_code == 201
    assert r2.json()["priority"] == "MEDIUM"

    # Emergency -> HIGH
    r3 = client.post("/api/requests", json={"type": "emergency"})
    assert r3.status_code == 201
    assert r3.json()["priority"] == "HIGH"

def test_duplicate_prevention():
    # Creating the exact same request within 5s returns existing request
    r_initial = client.post("/api/requests", json={"type": "food"})
    assert r_initial.status_code == 201
    first_id = r_initial.json()["id"]

    # Immediate duplicate request
    r_dup = client.post("/api/requests", json={"type": "food"})
    assert r_dup.status_code == 201
    assert r_dup.json()["id"] == first_id

def test_caregiver_workflow():
    # Create a washroom request
    created = client.post("/api/requests", json={"type": "washroom"}).json()
    req_id = created["id"]
    assert created["status"] == "NEW"

    # Acknowledge request
    ack_res = client.patch(f"/api/requests/{req_id}/acknowledge")
    assert ack_res.status_code == 200
    ack_data = ack_res.json()
    assert ack_data["status"] == "ACKNOWLEDGED"
    assert ack_data["acknowledged_at"] is not None

    # Resolve request
    res_res = client.patch(f"/api/requests/{req_id}/resolve", json={"resolution_note": "Assistance finished"})
    assert res_res.status_code == 200
    res_data = res_res.json()
    assert res_data["status"] == "RESOLVED"
    assert res_data["resolved_at"] is not None
    assert "Assistance finished" in res_data["resolution_note"]

def test_smart_room_control():
    # Turn light on with brightness 75
    l_res = client.patch("/api/room/light", json={"light_on": True, "light_brightness": 75})
    assert l_res.status_code == 200
    assert l_res.json()["light_on"] is True
    assert l_res.json()["light_brightness"] == 75

    # Turn fan to speed 4
    f_res = client.patch("/api/room/fan", json={"fan_on": True, "fan_speed": 4})
    assert f_res.status_code == 200
    assert f_res.json()["fan_on"] is True
    assert f_res.json()["fan_speed"] == 4

    # Verify persistent state via GET /api/room
    room_get = client.get("/api/room")
    assert room_get.status_code == 200
    assert room_get.json()["light_on"] is True
    assert room_get.json()["fan_speed"] == 4

def test_settings_persistence():
    # Update EAR threshold and speech rate
    update_res = client.patch("/api/settings", json={"ear_threshold": 0.25, "speech_rate": 1.2})
    assert update_res.status_code == 200
    assert update_res.json()["ear_threshold"] == 0.25
    assert update_res.json()["speech_rate"] == 1.2

    # Verify retrieval
    get_res = client.get("/api/settings")
    assert get_res.status_code == 200
    assert get_res.json()["ear_threshold"] == 0.25
    assert get_res.json()["speech_rate"] == 1.2

def test_invalid_api_requests():
    # Invalid request type
    bad_req = client.post("/api/requests", json={"type": "invalid_type_xyz"})
    assert bad_req.status_code == 400

    # Non-existent request ID
    not_found = client.get("/api/requests/non_existent_uuid_12345")
    assert not_found.status_code == 404

    # Invalid fan speed (> 5)
    bad_fan = client.patch("/api/room/fan", json={"fan_speed": 10})
    assert bad_fan.status_code == 422

def test_gesture_state_machine_logic():
    fsm = EyeBlinkStateMachine(
        short_min_ms=150,
        short_max_ms=650,
        medium_min_ms=700,
        medium_max_ms=1800,
        long_min_ms=2000,
        debounce_ms=200
    )

    t0 = 1000.0
    # Eyes open initially
    status, gesture, _ = fsm.process_eye_state(eyes_closed=False, timestamp=t0)
    assert gesture is None
    assert status == "Eyes Open"

    # Eyes close for 300ms (short blink)
    fsm.process_eye_state(eyes_closed=True, timestamp=t0 + 0.05)
    status, gesture, duration = fsm.process_eye_state(eyes_closed=False, timestamp=t0 + 0.35)
    assert gesture == "NEXT"
    assert 250 <= duration <= 350

    # Test cooldown: immediate blink during cooldown is ignored
    fsm.process_eye_state(eyes_closed=True, timestamp=t0 + 0.40)
    _, g_cool, _ = fsm.process_eye_state(eyes_closed=False, timestamp=t0 + 0.45)
    assert g_cool is None

    # Medium blink after cooldown (1000ms duration)
    t1 = t0 + 1.0
    fsm.process_eye_state(eyes_closed=True, timestamp=t1)
    status, gesture, duration = fsm.process_eye_state(eyes_closed=False, timestamp=t1 + 1.0)
    assert gesture == "SELECT"
    assert 950 <= duration <= 1050

    # Long closure (> 2000ms)
    t2 = t1 + 2.0
    fsm.process_eye_state(eyes_closed=True, timestamp=t2)
    # At 2100ms while still closed, triggers CANCEL early
    status, gesture, duration = fsm.process_eye_state(eyes_closed=True, timestamp=t2 + 2.1)
    assert gesture == "CANCEL"

def test_demo_dataset_seeding_and_reset():
    # Seed demo data
    seed_res = client.post("/api/settings/seed-demo")
    assert seed_res.status_code == 200

    # Verify requests has demo entries
    reqs = client.get("/api/requests").json()
    demo_reqs = [r for r in reqs if r["is_demo"]]
    assert len(demo_reqs) > 0

    # Reset demo data
    reset_res = client.post("/api/settings/reset-demo")
    assert reset_res.status_code == 200

    # Verify demo requests are cleared
    reqs_after = client.get("/api/requests").json()
    demo_reqs_after = [r for r in reqs_after if r["is_demo"]]
    assert len(demo_reqs_after) == 0

def test_sync_settings_from_db():
    from app.main import sync_settings_from_db
    from app.services.blink_detection import blink_detector
    from app.services.gesture_classifier import gesture_classifier
    from app.database.database import get_db

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE settings
        SET ear_threshold = 0.28, short_blink_max_ms = 600, medium_blink_min_ms = 700
        WHERE id = 1
    """)
    conn.commit()
    conn.close()

    sync_settings_from_db()
    assert blink_detector.ear_threshold == 0.28
    assert gesture_classifier.short_max_ms == 600
    assert gesture_classifier.medium_min_ms == 700

def test_gesture_closure_ms_tracking_and_no_deadzone():
    fsm = EyeBlinkStateMachine(
        short_min_ms=150,
        short_max_ms=650,
        medium_min_ms=700,
        medium_max_ms=1800,
        long_min_ms=2000,
        debounce_ms=100
    )

    t0 = 2000.0
    # Initially 0.0
    assert fsm.current_closure_ms == 0.0

    # Start closure at t0
    fsm.process_eye_state(eyes_closed=True, timestamp=t0)
    assert fsm.state == "CLOSURE_ACTIVE"

    # Still closed at t0 + 200ms -> current_closure_ms tracks 200ms in real-time
    fsm.process_eye_state(eyes_closed=True, timestamp=t0 + 0.20)
    assert fsm.state == "CLOSURE_ACTIVE"
    assert round(fsm.current_closure_ms, 0) == 200.0

    # Open eyes at 350ms -> gesture NEXT detected, closure reset to 0.0
    status, gesture, duration = fsm.process_eye_state(eyes_closed=False, timestamp=t0 + 0.35)
    assert gesture == "NEXT"
    assert fsm.current_closure_ms == 0.0

    # Verify no deadzone between 650ms and 700ms (e.g. at 670ms)
    t1 = t0 + 1.0
    fsm.process_eye_state(eyes_closed=True, timestamp=t1)
    # Reopen at 670ms: since effective_med_min = min(700, 651) = 651, 670ms classifies as SELECT
    status, gesture, duration = fsm.process_eye_state(eyes_closed=False, timestamp=t1 + 0.67)
    assert gesture == "SELECT"
    assert fsm.current_closure_ms == 0.0

def test_set_index_and_simulate_gesture():
    from app.services.menu_controller import menu_controller

    # Test set_index directly on MenuController
    menu_controller.set_index(3)
    assert menu_controller.active_index == 3
    assert menu_controller.get_current_item()["id"] == menu_controller.flat_items[3]["id"]

    # Test SET_INDEX via REST API /api/vision/simulate-gesture
    res = client.post("/api/vision/simulate-gesture", json={"gesture": "SET_INDEX:1"})
    assert res.status_code == 200
    data = res.json()
    assert data["menu_state"]["active_index"] == 1
    assert data["menu_state"]["current_item"]["id"] == menu_controller.flat_items[1]["id"]

    # Test Short Blink (NEXT) navigation
    res_down = client.post("/api/vision/simulate-gesture", json={"gesture": "NEXT"})
    assert res_down.status_code == 200
    assert res_down.json()["menu_state"]["active_index"] == 2

def test_standby_double_blink_wake_and_slide_timings_fsm():
    # Start in standby mode with exact slide timings: Short (150-650), Medium (700-2200), Long (3s / 3000ms)
    fsm = EyeBlinkStateMachine(
        short_min_ms=150,
        short_max_ms=650,
        medium_min_ms=700,
        medium_max_ms=2200,
        long_min_ms=3000,
        debounce_ms=200,
        standby_mode=True
    )

    t0 = 3000.0
    # 1st quick blink in standby -> ignored as menu command, awaits 2nd wake blink
    fsm.process_eye_state(eyes_closed=True, timestamp=t0)
    _, g1, _ = fsm.process_eye_state(eyes_closed=False, timestamp=t0 + 0.25)
    assert g1 is None
    assert fsm.standby_mode is True

    # 2nd quick blink within 1.5s -> triggers START_ASSISTANT and exits standby!
    fsm.process_eye_state(eyes_closed=True, timestamp=t0 + 0.55)
    _, g2, _ = fsm.process_eye_state(eyes_closed=False, timestamp=t0 + 0.80)
    assert g2 == "START_ASSISTANT"
    assert fsm.standby_mode is False

    # Short blink (300ms) -> NEXT
    t1 = t0 + 2.0
    fsm.process_eye_state(eyes_closed=True, timestamp=t1)
    _, g_short, _ = fsm.process_eye_state(eyes_closed=False, timestamp=t1 + 0.30)
    assert g_short == "NEXT"

    # Medium blink (1300ms) -> SELECT
    t2 = t1 + 1.5
    fsm.process_eye_state(eyes_closed=True, timestamp=t2)
    _, g_med, _ = fsm.process_eye_state(eyes_closed=False, timestamp=t2 + 1.30)
    assert g_med == "SELECT"

    # Long blink (3s = 3050ms) -> CANCEL
    t3 = t2 + 2.5
    fsm.process_eye_state(eyes_closed=True, timestamp=t3)
    _, g_long, _ = fsm.process_eye_state(eyes_closed=True, timestamp=t3 + 3.05)
    assert g_long == "CANCEL"

def test_unconscious_movement_detector_and_caregiver_alert():
    import numpy as np
    from app.services.motion_detector import UnconsciousMotionDetector

    detector = UnconsciousMotionDetector(
        enabled=True,
        motion_threshold=35.0,
        sustain_window_sec=2.0,
        min_sustain_sec=1.0,
        trigger_ratio=0.5,
        alert_cooldown_sec=25.0
    )

    class DummyLandmark:
        def __init__(self, x, y):
            self.x = x
            self.y = y

    def make_landmarks(cx, cy):
        lms = [DummyLandmark(cx, cy) for _ in range(300)]
        lms[1] = DummyLandmark(cx, cy)
        lms[33] = DummyLandmark(cx - 0.1, cy - 0.05)
        lms[263] = DummyLandmark(cx + 0.1, cy - 0.05)
        lms[152] = DummyLandmark(cx, cy + 0.15)
        return lms

    blank = np.zeros((240, 320, 3), dtype=np.uint8)
    t0 = 4000.0

    # Calm frames should not trigger
    for i in range(6):
        level, status, alert = detector.process_frame(blank, make_landmarks(0.5, 0.5), timestamp=t0 + i * 0.25)
        assert alert is False

    # Violent sustained oscillation over ~1.5s should trigger unconscious movement alert
    triggered = False
    for i in range(10):
        shift = 0.22 if i % 2 == 0 else -0.22
        level, status, alert = detector.process_frame(blank, make_landmarks(0.5 + shift, 0.5 + shift * 0.5), timestamp=t0 + 2.0 + i * 0.2)
        if alert:
            triggered = True
            assert status == "UNCONSCIOUS MOVEMENT"
            break
    assert triggered is True

    # Simulate unconscious movement alert via REST API -> creates HIGH priority caregiver request
    res = client.post("/api/vision/simulate-gesture", json={"gesture": "UNCONSCIOUS_MOVEMENT"})
    assert res.status_code == 200
    data = res.json()
    assert data["action_result"]["type"] == "unconscious_movement_emergency"
    assert data["action_result"]["request"]["priority"] == "HIGH"
    assert data["action_result"]["request"]["type"] == "unconscious_movement"

def test_research_backed_ear_filter_and_adaptive_fusion():
    from app.services.blink_detection import OneEuroFilter, BlinkDetectionService, calculate_modified_ear_3d, LEFT_EYE_CHORDS

    # 1. One Euro Filter suppresses jitter while keeping fast step transition
    filt = OneEuroFilter(min_cutoff=1.4, beta=0.08, d_cutoff=1.0)
    t = 100.0
    steady = [filt(0.32 + (0.015 if i % 2 == 0 else -0.015), t=t + i * 0.08) for i in range(6)]
    assert abs(steady[-1] - 0.32) < 0.02
    # Fast drop should track immediately rather than dragging high
    after_drop = filt(0.14, t=t + 0.56)
    assert after_drop < 0.23

    # 2. 3D 3-chord Modified EAR sanity check
    class Lm3D:
        def __init__(self, x, y, z=0.0):
            self.x, self.y, self.z = x, y, z

    lms = [Lm3D(0.5, 0.5, 0.0) for _ in range(478)]
    lms[33] = Lm3D(0.30, 0.50, 0.0)
    lms[133] = Lm3D(0.40, 0.50, 0.0)  # horizontal = 0.10
    lms[160], lms[144] = Lm3D(0.33, 0.48, 0.0), Lm3D(0.33, 0.51, 0.0)  # v1 = 0.03
    lms[159], lms[145] = Lm3D(0.35, 0.48, 0.0), Lm3D(0.35, 0.51, 0.0)  # v2 = 0.03
    lms[158], lms[153] = Lm3D(0.37, 0.48, 0.0), Lm3D(0.37, 0.51, 0.0)  # v3 = 0.03
    ear_val = calculate_modified_ear_3d(lms, LEFT_EYE_CHORDS, 320, 240)
    # 0.03 * 240 / (0.10 * 320) = 7.2 / 32.0 = 0.225
    assert 0.22 <= ear_val <= 0.23

    # Verify 3D depth preserves EAR even when horizontal 2D width foreshortens under head yaw
    lms[33] = Lm3D(0.32, 0.50, -0.04)
    lms[133] = Lm3D(0.38, 0.50, 0.04)  # 3D dist = hypot(0.06, 0.08) * 320 = 32 px!
    ear_yaw = calculate_modified_ear_3d(lms, LEFT_EYE_CHORDS, 320, 240)
    assert abs(ear_yaw - ear_val) < 0.005

    # 3. Adaptive baseline learning + downward gaze guard + Schmitt trigger
    svc = BlinkDetectionService()
    svc.set_ear_threshold(0.22)
    for _ in range(10):
        closed, conf, eff_th, baseline = svc.evaluate_closure(
            left_ear=0.35, right_ear=0.35, filtered_ear=0.35,
            blend_left=0.05, blend_right=0.05, look_down_score=0.10, currently_closed=False
        )
        assert closed is False
    assert baseline >= 0.34
    assert eff_th > 0.22  # Adapted upward for wide-eyed baseline

    # Looking down slightly lowers EAR to 0.23 without high neural blink -> must NOT false-trigger
    closed_down, _, _, _ = svc.evaluate_closure(
        left_ear=0.23, right_ear=0.23, filtered_ear=0.23,
        blend_left=0.10, blend_right=0.10, look_down_score=0.75, currently_closed=False
    )
    assert closed_down is False

    # Real blink (EAR drop + high neural blendshape) -> triggers closure reliably
    closed_real, conf_real, _, _ = svc.evaluate_closure(
        left_ear=0.15, right_ear=0.15, filtered_ear=0.15,
        blend_left=0.85, blend_right=0.85, look_down_score=0.10, currently_closed=False
    )
    assert closed_real is True
    assert conf_real >= 0.70

    # Verify /api/vision/status exposes research algorithms
    status_res = client.get("/api/vision/status")
    assert status_res.status_code == 200
    assert len(status_res.json()["research_algorithms"]) >= 3

    # End-to-end base64 frame decode test on POST /api/vision/process-frame
    import cv2, base64, numpy as np
    dummy_img = np.full((240, 320, 3), 128, dtype=np.uint8)
    _, buf = cv2.imencode(".jpg", dummy_img)
    b64_str = "data:image/jpeg;base64," + base64.b64encode(buf).decode()
    frame_res = client.post("/api/vision/process-frame", json={"image_base64": b64_str})
    assert frame_res.status_code == 200
    assert frame_res.json()["eye_status"] != "Error"




