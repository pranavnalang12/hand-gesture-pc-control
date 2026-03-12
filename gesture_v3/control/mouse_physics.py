
import math
import pyautogui
import numpy as np
from collections import deque
from gesture_v3 import config

pyautogui.FAILSAFE = False 

class PhysicsCursor:
    """
    Control Layer V6 (Air Mouse).
    Input: Relative Delta (dx, dy)
    Output: Relative Mouse Movement
    """
    def __init__(self):
        self.prev_dx = 0.0
        self.prev_dy = 0.0
        self.filtered_move_x = 0.0
        self.filtered_move_y = 0.0
        self.remainder_x = 0.0
        self.remainder_y = 0.0
        self.abs_x = None
        self.abs_y = None
        self.abs_hist_x = deque(maxlen=config.ABS_CURSOR_AVG_WINDOW)
        self.abs_hist_y = deque(maxlen=config.ABS_CURSOR_AVG_WINDOW)

    def update_relative(self, dx, dy, dt):
        """
        Process relative movement.
        """
        if dt <= 0:
            return

        # 1. Dead Zone
        mag = math.hypot(dx, dy)
        adaptive_dead_zone = config.MICRO_DEAD_ZONE if mag < 0.01 else config.DEAD_ZONE
        if mag < adaptive_dead_zone:
            return 
            
        # 2. Smoothing
        alpha = 1.0 - config.DELTA_SMOOTHING
        dx = alpha * dx + (1.0 - alpha) * self.prev_dx
        dy = alpha * dy + (1.0 - alpha) * self.prev_dy
        
        self.prev_dx = dx
        self.prev_dy = dy
        
        # 3. Acceleration
        gain = config.BASE_SENSITIVITY * (1.0 + config.ACCELERATION_FACTOR * mag)
        gain = min(gain, config.MAX_SENSITIVITY)
        
        move_x = dx * config.WINDOW_WIDTH * gain
        move_y = dy * config.WINDOW_HEIGHT * gain

        # 4. Smooth and clamp pixel movement to avoid jumpy cursor steps.
        beta = 1.0 - config.MOVE_SMOOTHING
        self.filtered_move_x = beta * move_x + (1.0 - beta) * self.filtered_move_x
        self.filtered_move_y = beta * move_y + (1.0 - beta) * self.filtered_move_y

        self.filtered_move_x = max(-config.MAX_PIXEL_STEP, min(config.MAX_PIXEL_STEP, self.filtered_move_x))
        self.filtered_move_y = max(-config.MAX_PIXEL_STEP, min(config.MAX_PIXEL_STEP, self.filtered_move_y))
        
        # Accumulate
        self.remainder_x += self.filtered_move_x
        self.remainder_y += self.filtered_move_y
        
        int_move_x = int(self.remainder_x)
        int_move_y = int(self.remainder_y)
        
        if int_move_x != 0 or int_move_y != 0:
            pyautogui.move(int_move_x, int_move_y, _pause=False)
            self.remainder_x -= int_move_x
            self.remainder_y -= int_move_y

    def update_absolute(self, norm_x, norm_y):
        """
        Map normalized fingertip coordinates to absolute screen coordinates with smoothing.
        """
        norm_x = max(0.0, min(1.0, norm_x))
        norm_y = max(0.0, min(1.0, norm_y))

        target_x = norm_x * (config.WINDOW_WIDTH - 1)
        target_y = norm_y * (config.WINDOW_HEIGHT - 1)
        self.abs_hist_x.append(target_x)
        self.abs_hist_y.append(target_y)
        target_x = float(np.mean(self.abs_hist_x))
        target_y = float(np.mean(self.abs_hist_y))

        if self.abs_x is None or self.abs_y is None:
            self.abs_x = target_x
            self.abs_y = target_y
        else:
            alpha = config.ABS_CURSOR_ALPHA
            self.abs_x = alpha * target_x + (1.0 - alpha) * self.abs_x
            self.abs_y = alpha * target_y + (1.0 - alpha) * self.abs_y

        cur_x, cur_y = pyautogui.position()
        dx = self.abs_x - cur_x
        dy = self.abs_y - cur_y
        jump = math.hypot(dx, dy)
        if jump > config.ABS_CURSOR_MAX_JUMP_PX:
            scale = config.ABS_CURSOR_MAX_JUMP_PX / jump
            self.abs_x = cur_x + dx * scale
            self.abs_y = cur_y + dy * scale
            dx = self.abs_x - cur_x
            dy = self.abs_y - cur_y
        if abs(dx) < config.ABS_CURSOR_DEADZONE_PX and abs(dy) < config.ABS_CURSOR_DEADZONE_PX:
            return

        pyautogui.moveTo(int(self.abs_x), int(self.abs_y), _pause=False)
