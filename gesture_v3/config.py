
"""
Centralized source of truth for all physics, UI, and logic constants.
"""
import math
import pyautogui

# --- SYSTEM ---
APP_NAME = "J.A.R.V.I.S Gesture Interface"
WINDOW_WIDTH, WINDOW_HEIGHT = pyautogui.size()
TARGET_FPS = 60
CAMERA_FRAME_WIDTH = 640
CAMERA_FRAME_HEIGHT = 480
CAMERA_BUFFERSIZE = 1

# --- PERCEPTION (OneEuroFilter) ---
# Low-jitter smoothing parameters
ONE_EURO_MIN_CUTOFF = 0.5   # Hz. Lower = more smoothing when slow
ONE_EURO_BETA = 4.0         # Reduced from 10.0 to 4.0 to reduce jitter/dancing
ONE_EURO_D_CUTOFF = 1.0     # Hz. Cutoff for derivative

# --- GESTURE CONFIG ---
# Confidence accumulation (0.0 to 1.0)
GESTURE_CONFIDENCE_THRESHOLD = 0.8  # Increased back to 0.8 (require more certainty)
CONFIDENCE_DECAY = 0.2             # Faster decay (forget partial pinches quickly)
CONFIDENCE_GROWTH = 0.15           # Slower growth (require sustained pinch)

# Pinch Thresholds (mm approx, relative to hand size)
PINCH_THRESHOLD_NORM = 0.07        # Increased to 0.07 (easier to trigger click)
PINCH_INDEX_THRESHOLD = 0.055
PINCH_MIDDLE_THRESHOLD = 0.055
PINCH_RING_THRESHOLD = 0.05
PINCH_PINKY_THRESHOLD = 0.05

# Gesture Stability
GESTURE_STABLE_FRAMES = 6
GESTURE_RELEASE_FRAMES = 2
SELECT_HOLD_SECONDS = 0.2
PALM_HOLD_SECONDS = 0.7
CLICK_MAX_HAND_VELOCITY = 1.8
PINCH_STABLE_FRAMES = 5
MOVE_STABLE_FRAMES = 2
SCROLL_STABLE_FRAMES = 5
FIST_STABLE_FRAMES = 6

# Z-axis Click
INDEX_FORWARD_Z_THRESHOLD = 0.018

# --- V6 RELATIVE PHYSICS (AIR MOUSE) ---
DEAD_ZONE = 0.002        # Anti-tremor: Movement below this is ignored
MICRO_DEAD_ZONE = 0.0012
BASE_SENSITIVITY = 3.0   # Base speed
ACCELERATION_FACTOR = 20.0 # Gain for fast movements
MAX_SENSITIVITY = 12.0   # Cap
DELTA_SMOOTHING = 0.6    # Lag reduction
MOVE_SMOOTHING = 0.45
MAX_PIXEL_STEP = 85

# --- GESTURES ---
# Pinch
PINCH_THRESHOLD_NORM = 0.06
CLICK_COOLDOWN = 0.4
LEFT_CLICK_COOLDOWN = 0.5
RIGHT_CLICK_COOLDOWN = 0.5
SYSTEM_GESTURE_COOLDOWN = 1.5
THUMBS_UP_COOLDOWN = 1.0
TOGGLE_SYSTEM_COOLDOWN = 1.0
PINCH_INDEX_RATIO = 0.48
PINCH_MIDDLE_RATIO = 0.5
PINCH_INDEX_RATIO_MIN = 0.30
PINCH_INDEX_RATIO_MAX = 0.58
PINCH_MIDDLE_RATIO_MIN = 0.30
PINCH_MIDDLE_RATIO_MAX = 0.60
PINCH_ENGAGE_SCALE = 0.90
PINCH_RELEASE_SCALE = 1.08
PINCH_CALIBRATION_SCALE = 0.58
PINCH_CALIBRATION_FRAMES = 45
PINCH_CLICK_MIN_SECONDS = 0.05
DRAG_HOLD_SECONDS = 0.28
FIST_HOLD_SECONDS = 0.35
OPEN_PALM_HOLD_SECONDS = 0.35

# Scroll
SCROLL_SPEED = 20
SCROLL_DEADZONE = 0.05
SCROLL_GESTURE_Y_DELTA = 0.003
SCROLL_COOLDOWN = 0.08
SCROLL_TRIGGER_DELTA = 0.015
SCROLL_HISTORY_FRAMES = 6
FIST_COMPACTNESS_RATIO = 1.18

# Drag (Toggle)
DRAG_TOGGLE_COOLDOWN = 1.0 # Prevent double-toggle
COLOR_DRAG_ACTIVE = (0, 255, 0) # Green (Locked)

# Absolute cursor movement
ABS_CURSOR_ALPHA = 0.35
ABS_CURSOR_DEADZONE_PX = 1.0
ABS_CURSOR_MAX_JUMP_PX = 220
ABS_CURSOR_AVG_WINDOW = 5

# Safe gesture area (normalized camera frame [0,1])
SAFE_AREA_MARGIN_X = 0.10
SAFE_AREA_MARGIN_Y = 0.12

# --- UI COLORS (BGR) ---
COLOR_IDLE = (255, 255, 0)      # Cyan
COLOR_MOVE = (255, 255, 255)    # White (Open Palm)
COLOR_CLICK = (0, 0, 255)       # Red
COLOR_RIGHT_CLICK = (255, 0, 0) # Blue
COLOR_SCROLL = (255, 0, 255)    # Magenta
COLOR_TEXT = (255, 255, 255)

# --- SAFETY ---
FAILSAFE_FPS = 15  # Minimum FPS to maintain active control
