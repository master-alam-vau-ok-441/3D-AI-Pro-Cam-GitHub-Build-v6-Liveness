import time
import cv2
import numpy as np


class LivenessVerifier:
    """
    Automates a live verification sequence on a static face/subject image
    so it behaves like a real-time liveness check:
      1. Straight / Still (সোজা স্থির)
      2. Look Down (নিচে মুখ নেওয়া)
      3. Turn Left (বামে মুখ ঘোরানো)
      4. Look Up (উপরে মুখ তাকানো)
    """

    DEFAULT_STEPS = [
        ("Straight Still", "LOOK STRAIGHT", 2.0),
        ("Look Down", "LOOK DOWN", 2.0),
        ("Turn Left", "TURN LEFT", 2.0),
        ("Look Up", "LOOK UP", 2.0),
    ]

    def __init__(self, steps=None):
        self.steps = steps or list(self.DEFAULT_STEPS)
        self.active = False
        self.loop = True
        self.step_index = 0
        self.step_start = 0.0
        self.completed_cycles = 0
        self.status_text = "IDLE"

    def start(self, loop: bool = True):
        self.active = True
        self.loop = loop
        self.step_index = 0
        self.step_start = time.monotonic()
        self.completed_cycles = 0
        self.status_text = self.steps[0][1]

    def stop(self):
        self.active = False
        self.status_text = "STOPPED"

    def current_step(self):
        if not self.active or not self.steps:
            return ("Straight Still", "IDLE", 0.0)
        name, label, duration = self.steps[self.step_index]
        elapsed = time.monotonic() - self.step_start
        progress = min(1.0, elapsed / max(0.1, duration))
        if elapsed >= duration:
            if self.step_index + 1 < len(self.steps):
                self.step_index += 1
                self.step_start = time.monotonic()
                name, label, duration = self.steps[self.step_index]
                progress = 0.0
            else:
                self.completed_cycles += 1
                if self.loop:
                    self.step_index = 0
                    self.step_start = time.monotonic()
                    name, label, duration = self.steps[0]
                    progress = 0.0
                else:
                    self.active = False
                    self.status_text = "VERIFIED"
                    return ("Straight Still", "VERIFIED", 1.0)
        self.status_text = label
        return (name, label, progress)

    def render_frame(self, img: np.ndarray, out_w: int = 640, out_h: int = 480, show_hud: bool = True) -> np.ndarray:
        if img is None:
            canvas = np.zeros((out_h, out_w, 3), dtype=np.uint8)
            cv2.putText(canvas, "LOAD SUBJECT PHOTO", (140, out_h // 2),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, (200, 220, 255), 2)
            return canvas

        step_name, label, progress = self.current_step()
        # Smooth ease-in-out curve for natural head/camera movement
        ease = 0.5 - 0.5 * np.cos(np.pi * progress)

        h, w = img.shape[:2]
        base_scale = max(out_w / w, out_h / h) * 1.28

        dx = 0.0
        dy = 0.0
        angle = 0.0
        scale = base_scale

        if step_name == "Straight Still":
            # Keep subject steady with subtle micro-breathing
            scale = base_scale * (1.0 + 0.008 * np.sin(np.pi * progress))
        elif step_name == "Look Down":
            # Camera moves slightly up / subject tilts down naturally
            dy = -h * 0.055 * ease
            angle = -3.0 * ease
            scale = base_scale * (1.0 + 0.02 * ease)
        elif step_name == "Turn Left":
            # Shift frame right so subject appears to turn left, with slight perspective roll
            dx = w * 0.075 * ease
            angle = 4.5 * ease
            scale = base_scale * (1.0 + 0.025 * ease)
        elif step_name == "Look Up":
            # Camera moves slightly down / subject tilts up
            dy = h * 0.06 * ease
            angle = 3.5 * ease
            scale = base_scale * (1.0 + 0.02 * ease)

        center = (w / 2.0, h / 2.0)
        M = cv2.getRotationMatrix2D(center, angle, scale)
        M[0, 2] += (out_w / 2.0 - center[0]) + dx
        M[1, 2] += (out_h / 2.0 - center[1]) + dy

        frame = cv2.warpAffine(
            img, M, (out_w, out_h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REFLECT_101,
        )

        # Subtle horizontal 3D-like parallax depth shading during turn
        if step_name == "Turn Left":
            shade = np.linspace(0.78, 1.04, out_w, dtype=np.float32)
            frame = np.clip(frame.astype(np.float32) * shade[None, :, None], 0, 255).astype(np.uint8)

        if show_hud:
            cv2.rectangle(frame, (16, 16), (out_w - 16, 64), (15, 23, 42), -1)
            cv2.rectangle(frame, (16, 16), (out_w - 16, 64), (34, 197, 94), 2)
            cv2.putText(frame, f"AUTO LIVENESS: {label}", (28, 47),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.72, (134, 239, 172), 2, cv2.LINE_AA)

            # Progress bar
            bar_x1, bar_y1, bar_x2, bar_y2 = 24, out_h - 34, out_w - 24, out_h - 18
            cv2.rectangle(frame, (bar_x1, bar_y1), (bar_x2, bar_y2), (30, 41, 59), -1)
            fill_x = bar_x1 + int((bar_x2 - bar_x1) * progress)
            cv2.rectangle(frame, (bar_x1, bar_y1), (fill_x, bar_y2), (56, 189, 248), -1)

        return frame
