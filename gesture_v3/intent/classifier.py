import math
import time
from collections import deque

from gesture_v3 import config


class GestureClassifier:
    def __init__(self):
        self.state = "IDLE"
        self.stability_counts = {}
        self.cooldowns = {
            "toggle_system": 0.0,
            "left_click": 0.0,
            "right_click": 0.0,
            "minimize_window": 0.0,
            "scroll": 0.0,
        }
        self.latches = {
            "left_click": False,
            "right_click": False,
            "toggle_system": False,
            "minimize_window": False,
        }
        self.pinch_index_threshold = config.PINCH_INDEX_RATIO
        self.pinch_middle_threshold = config.PINCH_MIDDLE_RATIO
        self.calibration_count = 0
        self.scroll_y_history = deque(maxlen=config.SCROLL_HISTORY_FRAMES)

        self.tip_ids = {
            "thumb": 4,
            "index": 8,
            "middle": 12,
            "ring": 16,
            "pinky": 20,
        }
        self.pip_ids = {
            "thumb": 3,
            "index": 6,
            "middle": 10,
            "ring": 14,
            "pinky": 18,
        }
        self.mcp_ids = {
            "thumb": 2,
            "index": 5,
            "middle": 9,
            "ring": 13,
            "pinky": 17,
        }

    def _distance(self, landmarks, a_idx, b_idx):
        a = landmarks[a_idx]
        b = landmarks[b_idx]
        return math.hypot(a.x - b.x, a.y - b.y)

    def _hand_scale(self, landmarks):
        wrist = landmarks[0]
        index_mcp = landmarks[5]
        palm_width = self._distance(landmarks, 5, 17)
        palm_height = math.hypot(index_mcp.x - wrist.x, index_mcp.y - wrist.y)
        return max(0.04, 0.5 * (palm_width + palm_height))

    def _cooldown_ready(self, key, now, cooldown_seconds):
        return (now - self.cooldowns.get(key, 0.0)) >= cooldown_seconds

    def _trigger_cooldown(self, key, now):
        self.cooldowns[key] = now

    def _is_stable(self, key, condition, required_frames):
        if condition:
            self.stability_counts[key] = self.stability_counts.get(key, 0) + 1
        else:
            self.stability_counts[key] = 0
        return self.stability_counts[key] >= required_frames

    def _clamp(self, value, low, high):
        return max(low, min(high, value))

    def _reset_tracking(self):
        self.scroll_y_history.clear()
        for key in ("scroll_pose", "index_only", "fist", "open_palm", "left_pinch", "right_pinch"):
            self.stability_counts[key] = 0

    def _finger_states(self, landmarks):
        # Robust thumb state: compare thumb tip spread from index MCP against IP spread.
        thumb_tip = landmarks[self.tip_ids["thumb"]]
        thumb_ip = landmarks[self.pip_ids["thumb"]]
        index_mcp = landmarks[self.mcp_ids["index"]]
        thumb_tip_spread = math.hypot(thumb_tip.x - index_mcp.x, thumb_tip.y - index_mcp.y)
        thumb_ip_spread = math.hypot(thumb_ip.x - index_mcp.x, thumb_ip.y - index_mcp.y)
        thumb_up = thumb_tip_spread > (thumb_ip_spread * 1.10)

        def finger_up(name):
            tip = landmarks[self.tip_ids[name]]
            pip = landmarks[self.pip_ids[name]]
            mcp = landmarks[self.mcp_ids[name]]
            return tip.y < pip.y < mcp.y

        return {
            "thumb": thumb_up,
            "index": finger_up("index"),
            "middle": finger_up("middle"),
            "ring": finger_up("ring"),
            "pinky": finger_up("pinky"),
        }

    def _update_calibration(self, fingers, index_ratio, middle_ratio):
        calibrate_pose = all(fingers.values())
        if not calibrate_pose or self.calibration_count >= config.PINCH_CALIBRATION_FRAMES:
            return

        self.calibration_count += 1
        alpha = 0.06
        self.pinch_index_threshold = (1.0 - alpha) * self.pinch_index_threshold + alpha * (
            index_ratio * config.PINCH_CALIBRATION_SCALE
        )
        self.pinch_middle_threshold = (1.0 - alpha) * self.pinch_middle_threshold + alpha * (
            middle_ratio * config.PINCH_CALIBRATION_SCALE
        )
        self.pinch_index_threshold = self._clamp(
            self.pinch_index_threshold, config.PINCH_INDEX_RATIO_MIN, config.PINCH_INDEX_RATIO_MAX
        )
        self.pinch_middle_threshold = self._clamp(
            self.pinch_middle_threshold, config.PINCH_MIDDLE_RATIO_MIN, config.PINCH_MIDDLE_RATIO_MAX
        )

    def _pinch_state(self, ratio, threshold, latch_open):
        engage = threshold * config.PINCH_ENGAGE_SCALE
        release = threshold * config.PINCH_RELEASE_SCALE
        return ratio < (release if latch_open else engage)

    def _build_meta(self, confidence, action, allow_cursor, pinch_index_ratio, pinch_middle_ratio):
        return {
            "confidence": confidence,
            "action": action,
            "allow_cursor": allow_cursor,
            "pinch_index_ratio": pinch_index_ratio,
            "pinch_middle_ratio": pinch_middle_ratio,
            "pinch_index_threshold": self.pinch_index_threshold,
            "pinch_middle_threshold": self.pinch_middle_threshold,
            "calibration_progress": min(1.0, self.calibration_count / max(1, config.PINCH_CALIBRATION_FRAMES)),
        }

    def process(self, landmarks, control_enabled=True, in_safe_area=True):
        now = time.time()
        if not landmarks:
            self.state = "NO_HAND"
            self._reset_tracking()
            return self.state, {"confidence": 0.0, "action": None, "allow_cursor": False}

        fingers = self._finger_states(landmarks)
        hand_scale = self._hand_scale(landmarks)

        pinch_index_ratio = self._distance(landmarks, 4, 8) / hand_scale
        pinch_middle_ratio = self._distance(landmarks, 4, 12) / hand_scale
        self._update_calibration(fingers, pinch_index_ratio, pinch_middle_ratio)

        index_pinch = self._pinch_state(
            pinch_index_ratio, self.pinch_index_threshold, self.latches["left_click"]
        )
        middle_pinch = self._pinch_state(
            pinch_middle_ratio, self.pinch_middle_threshold, self.latches["right_click"]
        )

        open_palm = all(fingers.values()) and not index_pinch and not middle_pinch
        index_only = (
            fingers["index"]
            and not fingers["middle"]
            and not fingers["ring"]
            and not fingers["pinky"]
            and not index_pinch
            and not middle_pinch
        )
        scroll_pose = (
            fingers["index"]
            and fingers["middle"]
            and not fingers["ring"]
            and not fingers["pinky"]
            and not index_pinch
            and not middle_pinch
        )

        # Fist uses both extension and compactness checks to avoid false negatives.
        compact_threshold = config.FIST_COMPACTNESS_RATIO
        wrist = landmarks[0]
        fingertip_compact = all(
            math.hypot(landmarks[idx].x - wrist.x, landmarks[idx].y - wrist.y) / hand_scale < compact_threshold
            for idx in (8, 12, 16, 20)
        )
        fist = (not fingers["index"] and not fingers["middle"] and not fingers["ring"] and not fingers["pinky"]) and fingertip_compact

        # Gesture priority and mutual exclusivity.
        if (
            self._is_stable("open_palm", open_palm, config.GESTURE_STABLE_FRAMES)
            and not self.latches["toggle_system"]
            and self._cooldown_ready("toggle_system", now, config.TOGGLE_SYSTEM_COOLDOWN)
        ):
            self._trigger_cooldown("toggle_system", now)
            self.latches["toggle_system"] = True
            self._reset_tracking()
            self.state = "TOGGLE_SYSTEM"
            return self.state, self._build_meta(1.0, "TOGGLE_SYSTEM", False, pinch_index_ratio, pinch_middle_ratio)
        if not open_palm:
            self.latches["toggle_system"] = False

        if not in_safe_area:
            self.state = "EDGE_GUARD"
            self._reset_tracking()
            return self.state, self._build_meta(0.75, None, False, pinch_index_ratio, pinch_middle_ratio)

        if not control_enabled:
            self.state = "SYSTEM_PAUSED"
            self._reset_tracking()
            return self.state, self._build_meta(0.9, None, False, pinch_index_ratio, pinch_middle_ratio)

        if (
            self._is_stable("left_pinch", index_pinch and not middle_pinch, config.PINCH_STABLE_FRAMES)
            and not self.latches["left_click"]
            and self._cooldown_ready("left_click", now, config.LEFT_CLICK_COOLDOWN)
        ):
            self._trigger_cooldown("left_click", now)
            self.latches["left_click"] = True
            self._reset_tracking()
            self.state = "LEFT_CLICK"
            return self.state, self._build_meta(0.97, "LEFT_CLICK", False, pinch_index_ratio, pinch_middle_ratio)
        if not index_pinch:
            self.latches["left_click"] = False
            self._is_stable("left_pinch", False, config.PINCH_STABLE_FRAMES)

        if (
            self._is_stable("right_pinch", middle_pinch and not index_pinch, config.PINCH_STABLE_FRAMES)
            and not self.latches["right_click"]
            and self._cooldown_ready("right_click", now, config.RIGHT_CLICK_COOLDOWN)
        ):
            self._trigger_cooldown("right_click", now)
            self.latches["right_click"] = True
            self._reset_tracking()
            self.state = "RIGHT_CLICK"
            return self.state, self._build_meta(0.97, "RIGHT_CLICK", False, pinch_index_ratio, pinch_middle_ratio)
        if not middle_pinch:
            self.latches["right_click"] = False
            self._is_stable("right_pinch", False, config.PINCH_STABLE_FRAMES)

        if (
            self._is_stable("fist", fist, config.FIST_STABLE_FRAMES)
            and not self.latches["minimize_window"]
            and self._cooldown_ready("minimize_window", now, config.SYSTEM_GESTURE_COOLDOWN)
        ):
            self._trigger_cooldown("minimize_window", now)
            self.latches["minimize_window"] = True
            self._reset_tracking()
            self.state = "MINIMIZE_WINDOW"
            return self.state, self._build_meta(0.98, "MINIMIZE_WINDOW", False, pinch_index_ratio, pinch_middle_ratio)
        if not fist:
            self.latches["minimize_window"] = False

        if self._is_stable("scroll_pose", scroll_pose, config.SCROLL_STABLE_FRAMES):
            avg_tip_y = (landmarks[8].y + landmarks[12].y) * 0.5
            self.scroll_y_history.append(avg_tip_y)
            if len(self.scroll_y_history) >= 2:
                delta = self.scroll_y_history[-1] - self.scroll_y_history[0]
                if abs(delta) >= config.SCROLL_TRIGGER_DELTA and self._cooldown_ready("scroll", now, config.SCROLL_COOLDOWN):
                    self._trigger_cooldown("scroll", now)
                    direction = 1 if delta < 0 else -1
                    self.state = "SCROLL"
                    return self.state, {
                        **self._build_meta(0.92, "SCROLL", False, pinch_index_ratio, pinch_middle_ratio),
                        "scroll_direction": direction,
                        "scroll_delta": delta,
                    }
            self.state = "SCROLL_READY"
            return self.state, self._build_meta(0.82, None, False, pinch_index_ratio, pinch_middle_ratio)

        self._is_stable("scroll_pose", False, config.SCROLL_STABLE_FRAMES)
        self.scroll_y_history.clear()

        if self._is_stable("index_only", index_only, config.MOVE_STABLE_FRAMES):
            self.state = "MOVE"
            return self.state, self._build_meta(0.94, None, True, pinch_index_ratio, pinch_middle_ratio)

        self._is_stable("index_only", False, config.MOVE_STABLE_FRAMES)
        self.state = "IDLE"
        return self.state, self._build_meta(0.6, None, False, pinch_index_ratio, pinch_middle_ratio)
