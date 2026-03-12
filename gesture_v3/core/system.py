
import cv2
import time
import pyautogui
from gesture_v3 import config
from gesture_v3.perception.tracker import HandTracker

class SystemController:
    """
    Core Application Loop (V3)
    Orchestrates: Camera -> Tracker -> Smoother -> Intent -> Physics -> UI -> Display
    """
    def __init__(self):
        self.running = True
        self.control_enabled = True
        self.cap = cv2.VideoCapture(0)
        pyautogui.FAILSAFE = False
        pyautogui.PAUSE = 0.0
        
        # Setup Camera
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.CAMERA_FRAME_WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.CAMERA_FRAME_HEIGHT)
        self.cap.set(cv2.CAP_PROP_FPS, config.TARGET_FPS)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, config.CAMERA_BUFFERSIZE)
        
        # Modules
        self.tracker = HandTracker()
        self.start_time = time.time()

    def _clamp(self, value, low, high):
        return max(low, min(high, value))

    def _safe_area_bounds(self):
        left = config.SAFE_AREA_MARGIN_X
        right = 1.0 - config.SAFE_AREA_MARGIN_X
        top = config.SAFE_AREA_MARGIN_Y
        bottom = 1.0 - config.SAFE_AREA_MARGIN_Y
        return left, top, right, bottom

    def _in_safe_area(self, x, y):
        left, top, right, bottom = self._safe_area_bounds()
        return left <= x <= right and top <= y <= bottom
        
    def run(self):
        print(f"[{config.APP_NAME}] System Initialized. Press 'Q' to Quit.")
        
        # Initialize Subsystems
        from gesture_v3.perception.smoothing import OneEuroFilter
        from gesture_v3.intent.classifier import GestureClassifier
        from gesture_v3.control.mouse_physics import PhysicsCursor
        from gesture_v3.ui.hud import CinematicHUD

        smoother = OneEuroFilter(
            time.time(),
            [0.5, 0.5],
            min_cutoff=config.ONE_EURO_MIN_CUTOFF,
            beta=config.ONE_EURO_BETA,
            d_cutoff=config.ONE_EURO_D_CUTOFF,
        )
        classifier = GestureClassifier()
        cursor = PhysicsCursor()
        hud = CinematicHUD()
        
        last_time = time.time()

        while self.running:
            # Time Delta
            current_time = time.time()
            dt = current_time - last_time
            last_time = current_time
            
            success, img = self.cap.read()
            if not success:
               continue

            # 1. Flip & Color correction
            img = cv2.flip(img, 1) # Mirror view
            img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            
            # 2. Perception (Tracking)
            frame_timestamp_ms = (current_time - self.start_time) * 1000
            
            # Safety Check: Low FPS
            fps = 1/dt if dt > 0 else 0
            if fps < config.FAILSAFE_FPS and (current_time - self.start_time) > 2.0:
                 cv2.putText(img, "SAFETY PAUSE: LOW FPS", (config.WINDOW_WIDTH//2 - 150, config.WINDOW_HEIGHT//2), 
                             cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
                 cv2.imshow(config.APP_NAME, img)
                 key = cv2.waitKey(1)
                 if key == ord('q'): self.running = False
                 continue

            detection_result = self.tracker.process(img_rgb, frame_timestamp_ms)
            
            hand_landmarks = None
            state = "IDLE"
            confidence = 0.0
            
            if detection_result.hand_landmarks:
                hand_landmarks = detection_result.hand_landmarks[0]
                
                # Use index fingertip for absolute cursor mapping.
                raw_point = hand_landmarks[8]
                norm_x, norm_y = raw_point.x, raw_point.y
                palm_x = (hand_landmarks[0].x + hand_landmarks[5].x + hand_landmarks[17].x) / 3.0
                palm_y = (hand_landmarks[0].y + hand_landmarks[5].y + hand_landmarks[17].y) / 3.0
                in_safe_area = self._in_safe_area(palm_x, palm_y)
                left, top, right, bottom = self._safe_area_bounds()

                # Map inside safe area to [0..1] so full screen remains reachable.
                mapped_x = self._clamp((norm_x - left) / max(1e-6, (right - left)), 0.0, 1.0)
                mapped_y = self._clamp((norm_y - top) / max(1e-6, (bottom - top)), 0.0, 1.0)
                
                # 3. Smoothing
                filtered_pos = smoother(current_time, [mapped_x, mapped_y])
                curr_x, curr_y = filtered_pos[0], filtered_pos[1]
                
                # 4. Intent Classification
                state, meta = classifier.process(
                    hand_landmarks, self.control_enabled, in_safe_area=in_safe_area
                )
                confidence = meta.get("confidence", 0.0)

                action = meta.get("action")
                allow_cursor = meta.get("allow_cursor", False)

                if action == "TOGGLE_SYSTEM":
                    self.control_enabled = not self.control_enabled
                elif action == "LEFT_CLICK":
                    pyautogui.click()
                    h, w, _ = img.shape
                    cv2.circle(img, (int(norm_x * w), int(norm_y * h)), 50, config.COLOR_CLICK, 3)
                elif action == "RIGHT_CLICK":
                    pyautogui.rightClick()
                elif action == "SCROLL":
                    direction = meta.get("scroll_direction", 0)
                    if direction != 0:
                        delta = abs(meta.get("scroll_delta", 0.0))
                        scale = max(1.0, min(2.3, delta / max(1e-6, config.SCROLL_TRIGGER_DELTA)))
                        pyautogui.scroll(int(direction * config.SCROLL_SPEED * scale))
                elif action == "MINIMIZE_WINDOW":
                    try:
                        pyautogui.hotkey("alt", "space")
                        pyautogui.press("n")
                    except Exception:
                        pyautogui.hotkey("win", "down")

                if allow_cursor and in_safe_area:
                    cursor.update_absolute(curr_x, curr_y)

                # Visual feedback: safe area + finger markers + pinch lines.
                h, w, _ = img.shape
                sx1, sy1 = int(left * w), int(top * h)
                sx2, sy2 = int(right * w), int(bottom * h)
                safe_color = (0, 220, 0) if in_safe_area else (0, 0, 255)
                cv2.rectangle(img, (sx1, sy1), (sx2, sy2), safe_color, 2)
                cv2.circle(img, (int(norm_x * w), int(norm_y * h)), 7, (255, 255, 255), -1)
                thumb = hand_landmarks[4]
                index = hand_landmarks[8]
                middle = hand_landmarks[12]
                thumb_px = (int(thumb.x * w), int(thumb.y * h))
                index_px = (int(index.x * w), int(index.y * h))
                middle_px = (int(middle.x * w), int(middle.y * h))
                cv2.circle(img, thumb_px, 8, (0, 255, 255), -1)
                cv2.circle(img, index_px, 8, (0, 255, 0), -1)
                cv2.circle(img, middle_px, 8, (255, 255, 0), -1)
                cv2.line(img, thumb_px, index_px, (0, 255, 0), 2)
                cv2.line(img, thumb_px, middle_px, (255, 255, 0), 2)

                # 5. UI Layer
                hud.draw(img, hand_landmarks, state, confidence, meta)
                
            else:
                # HAND LOST SAFETY
                classifier.process(None, self.control_enabled)

                hud.draw(img, None, "IDLE", 0.0, {})
            
            # Physics call handles internally now (update_relative called above)


            # 7. System Info
            fps = 1/dt if dt > 0 else 0
            cv2.putText(img, f"J.A.R.V.I.S  |  FPS: {int(fps)}", (20, 30), cv2.FONT_HERSHEY_PLAIN, 1, (200, 255, 200), 1)
            control_text = "ON" if self.control_enabled else "OFF"
            cv2.putText(img, f"CONTROL: {control_text}", (20, 50), cv2.FONT_HERSHEY_PLAIN, 1, (120, 255, 120) if self.control_enabled else (120, 120, 255), 1)

            # 8. Display
            cv2.imshow(config.APP_NAME, img)

            # 9. Inputs
            key = cv2.waitKey(1)
            if key == ord('q'):
                self.running = False

        self.cap.release()
        cv2.destroyAllWindows()
