import base64
import json
import math
import signal
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import cv2
import mediapipe as mp
import pyautogui


pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.0

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]


@dataclass
class GestureConfig:
    camera_id: int = 0
    frame_width: int = 1280
    frame_height: int = 720

    detect_conf: float = 0.7
    track_conf: float = 0.7

    stable_frames: int = 6
    pinch_stable_frames: int = 3
    scroll_stable_frames: int = 5
    move_stable_frames: int = 3

    left_click_cooldown: float = 0.45
    right_click_cooldown: float = 0.45
    toggle_cooldown: float = 1.0
    minimize_cooldown: float = 1.2
    scroll_cooldown: float = 0.08

    pinch_index_ratio: float = 0.50
    pinch_middle_ratio: float = 0.52
    pinch_engage_scale: float = 1.00
    pinch_release_scale: float = 1.15
    pinch_dominance_ratio: float = 0.93

    fist_compact_ratio: float = 1.12
    scroll_trigger_delta: float = 0.012
    scroll_history_frames: int = 6
    scroll_step: int = 36

    cursor_ema_alpha: float = 0.30
    cursor_avg_window: int = 4
    cursor_deadzone_px: float = 1.2
    cursor_max_jump_px: float = 220.0
    preview_width: int = 640
    preview_height: int = 360
    preview_fps: float = 8.0
    preview_jpeg_quality: int = 70


class HandLandmarkDetector:
    def __init__(self, cfg: GestureConfig):
        self.cfg = cfg
        self.mode = None
        self.hands = None
        self.connections = HAND_CONNECTIONS
        self._init_backend()

    def _init_backend(self):
        if hasattr(mp, "solutions"):
            self.hands = mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=1,
                model_complexity=1,
                min_detection_confidence=self.cfg.detect_conf,
                min_tracking_confidence=self.cfg.track_conf,
            )
            self.connections = list(mp.solutions.hands.HAND_CONNECTIONS)
            self.mode = "solutions"
            return

        task_path = Path(__file__).resolve().parents[1] / "hand_landmarker.task"
        if not task_path.exists():
            raise RuntimeError(f"MediaPipe tasks backend requires model file: {task_path}")

        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        options = vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(task_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=self.cfg.detect_conf,
            min_hand_presence_confidence=self.cfg.detect_conf,
            min_tracking_confidence=self.cfg.track_conf,
        )
        self.hands = vision.HandLandmarker.create_from_options(options)
        self.mode = "tasks"

    def process(self, frame_bgr):
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        if self.mode == "solutions":
            result = self.hands.process(rgb)
            if not result.multi_hand_landmarks:
                return None, None
            landmarks = result.multi_hand_landmarks[0].landmark
            label = "Right"
            if result.multi_handedness:
                label = result.multi_handedness[0].classification[0].label
            return landmarks, label

        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        timestamp_ms = int(time.time() * 1000)
        result = self.hands.detect_for_video(mp_image, timestamp_ms)
        if not result.hand_landmarks:
            return None, None

        landmarks = result.hand_landmarks[0]
        label = "Right"
        if result.handedness and len(result.handedness) > 0 and len(result.handedness[0]) > 0:
            label = result.handedness[0][0].category_name or "Right"
        return landmarks, label

    def draw(self, frame_bgr, landmarks):
        if not landmarks:
            return
        h, w, _ = frame_bgr.shape
        points = [(int(p.x * w), int(p.y * h)) for p in landmarks]
        for a, b in self.connections:
            if a < len(points) and b < len(points):
                cv2.line(frame_bgr, points[a], points[b], (100, 220, 180), 2)
        for i, (x, y) in enumerate(points):
            color = (0, 255, 255) if i in (4, 8, 12, 16, 20) else (255, 210, 120)
            radius = 5 if i in (4, 8, 12, 16, 20) else 3
            cv2.circle(frame_bgr, (x, y), radius, color, -1)

    def close(self):
        self.hands.close()


class CursorSmoother:
    def __init__(self, cfg: GestureConfig):
        self.cfg = cfg
        self.screen_w, self.screen_h = pyautogui.size()
        self.smoothed_x = None
        self.smoothed_y = None
        self.hist_x = deque(maxlen=cfg.cursor_avg_window)
        self.hist_y = deque(maxlen=cfg.cursor_avg_window)

    def move(self, x_norm, y_norm):
        target_x = max(0.0, min(1.0, x_norm)) * (self.screen_w - 1)
        target_y = max(0.0, min(1.0, y_norm)) * (self.screen_h - 1)

        self.hist_x.append(target_x)
        self.hist_y.append(target_y)
        avg_x = sum(self.hist_x) / len(self.hist_x)
        avg_y = sum(self.hist_y) / len(self.hist_y)

        if self.smoothed_x is None or self.smoothed_y is None:
            self.smoothed_x, self.smoothed_y = avg_x, avg_y
        else:
            a = self.cfg.cursor_ema_alpha
            self.smoothed_x = a * avg_x + (1.0 - a) * self.smoothed_x
            self.smoothed_y = a * avg_y + (1.0 - a) * self.smoothed_y

        cur_x, cur_y = pyautogui.position()
        dx = self.smoothed_x - cur_x
        dy = self.smoothed_y - cur_y
        jump = math.hypot(dx, dy)
        if jump > self.cfg.cursor_max_jump_px:
            k = self.cfg.cursor_max_jump_px / jump
            self.smoothed_x = cur_x + dx * k
            self.smoothed_y = cur_y + dy * k
            dx = self.smoothed_x - cur_x
            dy = self.smoothed_y - cur_y

        if abs(dx) < self.cfg.cursor_deadzone_px and abs(dy) < self.cfg.cursor_deadzone_px:
            return
        pyautogui.moveTo(int(self.smoothed_x), int(self.smoothed_y))


class GestureStateManager:
    def __init__(self, cfg: GestureConfig):
        self.cfg = cfg
        self.control_enabled = True
        self.cooldowns = {
            "left": 0.0,
            "right": 0.0,
            "toggle": 0.0,
            "minimize": 0.0,
            "scroll": 0.0,
        }
        self.latches = {"left": False, "right": False, "toggle": False, "minimize": False}
        self.stability = {}
        self.scroll_y_history = deque(maxlen=cfg.scroll_history_frames)

    @staticmethod
    def _dist(lm, a, b):
        pa, pb = lm[a], lm[b]
        return math.hypot(pa.x - pb.x, pa.y - pb.y)

    def _hand_scale(self, lm):
        wrist = lm[0]
        index_mcp = lm[5]
        palm_w = self._dist(lm, 5, 17)
        palm_h = math.hypot(index_mcp.x - wrist.x, index_mcp.y - wrist.y)
        return max(0.04, 0.5 * (palm_w + palm_h))

    def _stable(self, key, condition, need):
        if condition:
            self.stability[key] = self.stability.get(key, 0) + 1
        else:
            self.stability[key] = 0
        return self.stability[key] >= need

    def _ready(self, key, cooldown):
        return (time.time() - self.cooldowns[key]) >= cooldown

    def _trigger(self, key):
        self.cooldowns[key] = time.time()

    def _pinch(self, ratio, threshold, latch_open):
        engage = threshold * self.cfg.pinch_engage_scale
        release = threshold * self.cfg.pinch_release_scale
        return ratio < (release if latch_open else engage)

    def _finger_states(self, lm, handedness):
        thumb_tip = lm[4]
        thumb_ip = lm[3]
        thumb_is_up = thumb_tip.x > thumb_ip.x if handedness == "Right" else thumb_tip.x < thumb_ip.x
        fingers = {
            "thumb": thumb_is_up,
            "index": lm[8].y < lm[6].y,
            "middle": lm[12].y < lm[10].y,
            "ring": lm[16].y < lm[14].y,
            "pinky": lm[20].y < lm[18].y,
        }
        return fingers

    def classify(self, lm, handedness):
        if not lm:
            self.scroll_y_history.clear()
            return {
                "gesture": "NO_HAND",
                "action": None,
                "allow_cursor": False,
                "fingers": None,
                "pinch_index_ratio": None,
                "pinch_middle_ratio": None,
            }

        hs = self._hand_scale(lm)
        fingers = self._finger_states(lm, handedness)

        pinch_idx_ratio = self._dist(lm, 4, 8) / hs
        pinch_mid_ratio = self._dist(lm, 4, 12) / hs
        index_pinch = self._pinch(pinch_idx_ratio, self.cfg.pinch_index_ratio, self.latches["left"])
        middle_pinch = self._pinch(pinch_mid_ratio, self.cfg.pinch_middle_ratio, self.latches["right"])

        open_palm = all(fingers.values()) and (not index_pinch) and (not middle_pinch)
        index_only = (
            fingers["index"] and not fingers["middle"] and not fingers["ring"] and not fingers["pinky"]
            and (not index_pinch) and (not middle_pinch)
        )
        scroll_pose = (
            fingers["index"] and fingers["middle"] and not fingers["ring"] and not fingers["pinky"]
            and (not index_pinch) and (not middle_pinch)
        )
        wrist = lm[0]
        compact = all(
            math.hypot(lm[idx].x - wrist.x, lm[idx].y - wrist.y) / hs < self.cfg.fist_compact_ratio
            for idx in (8, 12, 16, 20)
        )
        fist = (not fingers["index"]) and (not fingers["middle"]) and (not fingers["ring"]) and (not fingers["pinky"]) and compact
        move_pose = (
            fingers["index"]
            and (not index_pinch)
            and (not middle_pinch)
            and (not scroll_pose)
            and (not fist)
        )

        meta = {
            "fingers": fingers,
            "pinch_index_ratio": pinch_idx_ratio,
            "pinch_middle_ratio": pinch_mid_ratio,
            "pinch_index_thresh": self.cfg.pinch_index_ratio,
            "pinch_middle_thresh": self.cfg.pinch_middle_ratio,
            "action": None,
            "allow_cursor": False,
            "gesture": "IDLE",
        }

        # Priority order for mutual exclusivity.
        if self._stable("toggle", open_palm, self.cfg.stable_frames) and (not self.latches["toggle"]) and self._ready("toggle", self.cfg.toggle_cooldown):
            self._trigger("toggle")
            self.latches["toggle"] = True
            self.control_enabled = not self.control_enabled
            self.scroll_y_history.clear()
            meta["gesture"] = "SYSTEM_ON" if self.control_enabled else "SYSTEM_OFF"
            meta["action"] = "TOGGLE"
            return meta
        if not open_palm:
            self.latches["toggle"] = False

        if not self.control_enabled:
            self.scroll_y_history.clear()
            meta["gesture"] = "PAUSED"
            return meta

        left_dominant = pinch_idx_ratio <= (pinch_mid_ratio * self.cfg.pinch_dominance_ratio)
        right_dominant = pinch_mid_ratio <= (pinch_idx_ratio * self.cfg.pinch_dominance_ratio)

        if self._stable("left", index_pinch and left_dominant, self.cfg.pinch_stable_frames) and (not self.latches["left"]) and self._ready("left", self.cfg.left_click_cooldown):
            self._trigger("left")
            self.latches["left"] = True
            self.scroll_y_history.clear()
            meta["gesture"] = "LEFT_CLICK"
            meta["action"] = "LEFT_CLICK"
            return meta
        if not index_pinch:
            self.latches["left"] = False

        if self._stable("right", middle_pinch and right_dominant, self.cfg.pinch_stable_frames) and (not self.latches["right"]) and self._ready("right", self.cfg.right_click_cooldown):
            self._trigger("right")
            self.latches["right"] = True
            self.scroll_y_history.clear()
            meta["gesture"] = "RIGHT_CLICK"
            meta["action"] = "RIGHT_CLICK"
            return meta
        if not middle_pinch:
            self.latches["right"] = False

        if self._stable("fist", fist, self.cfg.stable_frames) and (not self.latches["minimize"]) and self._ready("minimize", self.cfg.minimize_cooldown):
            self._trigger("minimize")
            self.latches["minimize"] = True
            self.scroll_y_history.clear()
            meta["gesture"] = "MINIMIZE_WINDOW"
            meta["action"] = "MINIMIZE"
            return meta
        if not fist:
            self.latches["minimize"] = False

        if self._stable("scroll", scroll_pose, self.cfg.scroll_stable_frames):
            avg_y = (lm[8].y + lm[12].y) * 0.5
            self.scroll_y_history.append(avg_y)
            if len(self.scroll_y_history) >= 2:
                dy = self.scroll_y_history[-1] - self.scroll_y_history[0]
                if abs(dy) >= self.cfg.scroll_trigger_delta and self._ready("scroll", self.cfg.scroll_cooldown):
                    self._trigger("scroll")
                    meta["gesture"] = "SCROLL_UP" if dy < 0 else "SCROLL_DOWN"
                    meta["action"] = "SCROLL"
                    meta["scroll_dir"] = 1 if dy < 0 else -1
                    meta["scroll_delta"] = dy
                    return meta
            meta["gesture"] = "SCROLL_READY"
            return meta
        self.scroll_y_history.clear()

        # Movement is intentionally more permissive than strict index_only to avoid lockups.
        if self._stable("move", index_only or move_pose, self.cfg.move_stable_frames):
            meta["gesture"] = "MOVE_CURSOR"
            meta["allow_cursor"] = True
            return meta

        return meta


class MouseActions:
    def __init__(self, cfg: GestureConfig):
        self.cfg = cfg

    def execute(self, action, meta):
        if action == "LEFT_CLICK":
            pyautogui.click()
        elif action == "RIGHT_CLICK":
            pyautogui.rightClick()
        elif action == "SCROLL":
            step_scale = min(2.2, max(1.0, abs(meta.get("scroll_delta", 0.0)) / self.cfg.scroll_trigger_delta))
            pyautogui.scroll(int(meta.get("scroll_dir", 0) * self.cfg.scroll_step * step_scale))
        elif action == "MINIMIZE":
            try:
                pyautogui.hotkey("alt", "space")
                pyautogui.press("n")
            except Exception:
                pyautogui.hotkey("win", "down")


def draw_debug(frame, meta, control_enabled):
    status = meta.get("gesture", "IDLE")
    fingers = meta.get("fingers") or {}
    idx_ratio = meta.get("pinch_index_ratio")
    mid_ratio = meta.get("pinch_middle_ratio")
    idx_thr = meta.get("pinch_index_thresh")
    mid_thr = meta.get("pinch_middle_thresh")

    panel_h = 140
    cv2.rectangle(frame, (10, 10), (620, panel_h), (20, 30, 45), -1)
    cv2.putText(frame, f"Gesture: {status}", (24, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (180, 255, 220), 2)
    cv2.putText(
        frame,
        f"Control: {'ON' if control_enabled else 'OFF'}",
        (24, 62),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (120, 220, 255) if control_enabled else (120, 120, 255),
        2,
    )
    if idx_ratio is not None and mid_ratio is not None:
        cv2.putText(
            frame,
            f"Thumb-Index: {idx_ratio:.3f} (th:{idx_thr:.3f}) | Thumb-Middle: {mid_ratio:.3f} (th:{mid_thr:.3f})",
            (24, 88),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (210, 220, 240),
            1,
        )
    if fingers:
        finger_text = f"T:{int(fingers['thumb'])} I:{int(fingers['index'])} M:{int(fingers['middle'])} R:{int(fingers['ring'])} P:{int(fingers['pinky'])}"
        cv2.putText(frame, f"Finger states: {finger_text}", (24, 112), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 210, 150), 1)
    cv2.putText(frame, "Q: Quit | Open Palm: Toggle", (24, 132), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (170, 180, 210), 1)


def draw_finger_lines(frame, lm):
    if not lm:
        return
    h, w, _ = frame.shape
    thumb = (int(lm[4].x * w), int(lm[4].y * h))
    index = (int(lm[8].x * w), int(lm[8].y * h))
    middle = (int(lm[12].x * w), int(lm[12].y * h))
    cv2.circle(frame, thumb, 6, (0, 255, 255), -1)
    cv2.circle(frame, index, 6, (0, 255, 0), -1)
    cv2.circle(frame, middle, 6, (255, 255, 0), -1)
    cv2.line(frame, thumb, index, (0, 255, 0), 2)
    cv2.line(frame, thumb, middle, (255, 255, 0), 2)


def emit_event(event_type, payload):
    message = {"type": event_type, **payload}
    print(json.dumps(message), flush=True)


class CameraModeController:
    def __init__(self, mode="background"):
        self.mode = mode
        self.lock = threading.Lock()

    def set_mode(self, mode):
        with self.lock:
            self.mode = mode if mode in {"background", "dashboard", "external"} else "background"

    def get_mode(self):
        with self.lock:
            return self.mode


def stdin_command_loop(mode_ctrl, stop_event):
    while not stop_event.is_set():
        line = sys.stdin.readline()
        if not line:
            time.sleep(0.05)
            continue

        try:
            data = json.loads(line.strip())
        except json.JSONDecodeError:
            continue

        command = str(data.get("command") or "").lower()
        if command == "mode":
            mode_ctrl.set_mode(str(data.get("mode") or "background").lower())
            emit_event("mode_state", {"mode": mode_ctrl.get_mode()})
        elif command == "stop":
            stop_event.set()
            break


def main():
    cfg = GestureConfig()
    detector = HandLandmarkDetector(cfg)
    state_mgr = GestureStateManager(cfg)
    cursor = CursorSmoother(cfg)
    mouse = MouseActions(cfg)
    requested_mode = "background"
    for arg in sys.argv[1:]:
        if arg.startswith("--mode="):
            requested_mode = arg.split("=", 1)[1].strip().lower() or "background"
    mode_ctrl = CameraModeController(mode=requested_mode)
    stop_event = threading.Event()

    signal.signal(signal.SIGTERM, lambda *_args: stop_event.set())
    signal.signal(signal.SIGINT, lambda *_args: stop_event.set())

    stdin_thread = threading.Thread(
        target=stdin_command_loop,
        args=(mode_ctrl, stop_event),
        daemon=True,
    )
    stdin_thread.start()

    cap = cv2.VideoCapture(cfg.camera_id)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.frame_width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.frame_height)

    last_preview_sent_at = 0.0
    external_window_open = False
    emit_event("ready", {"mode": mode_ctrl.get_mode()})

    while not stop_event.is_set():
        ok, frame = cap.read()
        if not ok:
            time.sleep(0.02)
            continue

        frame = cv2.flip(frame, 1)
        landmarks, handedness = detector.process(frame)

        meta = state_mgr.classify(landmarks, handedness or "Right")
        action = meta.get("action")
        if action:
            mouse.execute(action, meta)

        if landmarks and meta.get("allow_cursor"):
            cursor.move(landmarks[8].x, landmarks[8].y)

        detector.draw(frame, landmarks)
        draw_finger_lines(frame, landmarks)
        draw_debug(frame, meta, state_mgr.control_enabled)
        current_mode = mode_ctrl.get_mode()
        if current_mode == "dashboard":
            now = time.time()
            if now - last_preview_sent_at >= (1.0 / max(cfg.preview_fps, 0.1)):
                preview_frame = cv2.resize(frame, (cfg.preview_width, cfg.preview_height))
                ok_jpg, encoded = cv2.imencode(
                    ".jpg",
                    preview_frame,
                    [int(cv2.IMWRITE_JPEG_QUALITY), cfg.preview_jpeg_quality],
                )
                if ok_jpg:
                    emit_event(
                        "preview_frame",
                        {"image": base64.b64encode(encoded.tobytes()).decode("ascii")},
                    )
                    last_preview_sent_at = now
        elif current_mode == "external":
            external_window_open = True
            cv2.imshow("Virtual Mouse - Gesture Control", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                stop_event.set()
                break
        elif external_window_open:
            cv2.destroyAllWindows()
            external_window_open = False

    cap.release()
    detector.close()
    cv2.destroyAllWindows()
    emit_event("stopped", {})


if __name__ == "__main__":
    main()
