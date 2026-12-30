import cv2
import numpy as np


EFFECT_LIST = [
    "Normal",
    "Grayscale",
    "Edge 3D",
    "Warm",
    "Cool",
    "Mirror",
    "Blur",
    "Sharpen",
    "Invert",
    "Sepia",
    "Cartoon",
    "Sketch",
    "Vignette",
    "Emboss",
    "HDR Enhance",
    "Night Vision",
]


def apply_effect(frame: np.ndarray, mode: str) -> np.ndarray:
    if frame is None:
        return frame

    if mode == "Grayscale":
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    if mode == "Edge 3D":
        edges = cv2.Canny(frame, 80, 180)
        return cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
    if mode == "Warm":
        lut = frame.astype(np.float32) * np.array([0.85, 1.0, 1.18])
        return np.clip(lut, 0, 255).astype(np.uint8)
    if mode == "Cool":
        lut = frame.astype(np.float32) * np.array([1.18, 1.0, 0.85])
        return np.clip(lut, 0, 255).astype(np.uint8)
    if mode == "Mirror":
        return cv2.flip(frame, 1)
    if mode == "Blur":
        return cv2.GaussianBlur(frame, (17, 17), 0)
    if mode == "Sharpen":
        kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
        return cv2.filter2D(frame, -1, kernel)
    if mode == "Invert":
        return cv2.bitwise_not(frame)
    if mode == "Sepia":
        kernel = np.array([
            [0.272, 0.534, 0.131],
            [0.349, 0.686, 0.168],
            [0.393, 0.769, 0.189],
        ])
        return np.clip(cv2.transform(frame, kernel), 0, 255).astype(np.uint8)
    if mode == "Cartoon":
        gray = cv2.medianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), 5)
        edges = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 9, 9)
        color = cv2.bilateralFilter(frame, 9, 250, 250)
        return cv2.bitwise_and(color, color, mask=edges)
    if mode == "Sketch":
        gray, _ = cv2.pencilSketch(frame, sigma_s=60, sigma_r=0.07, shade_factor=0.05)
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    if mode == "Vignette":
        h, w = frame.shape[:2]
        kx = cv2.getGaussianKernel(w, w / 2.2)
        ky = cv2.getGaussianKernel(h, h / 2.2)
        mask = (ky * kx.T)
        mask /= mask.max()
        out = frame.astype(np.float32)
        for i in range(3):
            out[:, :, i] *= mask
        return np.clip(out, 0, 255).astype(np.uint8)
    if mode == "Emboss":
        kernel = np.array([[-2, -1, 0], [-1, 1, 1], [0, 1, 2]])
        return cv2.filter2D(frame, -1, kernel) + 128
    if mode == "HDR Enhance":
        return cv2.detailEnhance(frame, sigma_s=12, sigma_r=0.15)
    if mode == "Night Vision":
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        out = np.zeros_like(frame)
        out[:, :, 1] = np.clip(gray.astype(np.float32) * 1.35, 0, 255).astype(np.uint8)
        return out
    return frame


def animate_image_to_frame(img: np.ndarray, motion_mode: str, phase: float, out_w: int = 640, out_h: int = 480) -> np.ndarray:
    h, w = img.shape[:2]
    scale_base = max(out_w / w, out_h / h) * 1.25
    zoom, dx, dy, angle = scale_base, 0.0, 0.0, 0.0
    s, c = np.sin(phase), np.cos(phase)

    if motion_mode == "Rotate Left":
        angle = (phase * 40.0) % 360.0
    elif motion_mode == "Rotate Right":
        angle = -(phase * 40.0) % 360.0
    elif motion_mode == "Pan Right":
        dx = s * (w * 0.08)
    elif motion_mode == "Pan Left":
        dx = -s * (w * 0.08)
    elif motion_mode == "Pan Up":
        dy = -s * (h * 0.08)
    elif motion_mode == "Pan Down":
        dy = s * (h * 0.08)
    elif motion_mode == "Orbit 3D":
        dx = s * (w * 0.06)
        dy = c * (h * 0.04)
        angle = s * 8.0
    elif motion_mode == "Zoom Pulse":
        zoom = scale_base * (1.0 + 0.12 * s)
    elif motion_mode == "Tilt Sway":
        angle = s * 12.0
        dx = c * (w * 0.03)

    center = (w / 2.0, h / 2.0)
    M = cv2.getRotationMatrix2D(center, angle, zoom)
    M[0, 2] += (out_w / 2.0 - center[0]) + dx
    M[1, 2] += (out_h / 2.0 - center[1]) + dy
    return cv2.warpAffine(img, M, (out_w, out_h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def apply_background(frame: np.ndarray, bg_img: np.ndarray | None, bg_mode: str = "None",
                     alpha: float = 0.35, solid_bgr: tuple[int, int, int] = (0, 255, 0),
                     blur_amount: int = 21) -> np.ndarray:
    h, w = frame.shape[:2]
    if bg_mode == "Blur Background":
        k = max(3, blur_amount if blur_amount % 2 == 1 else blur_amount + 1)
        return cv2.addWeighted(frame, 1.0 - alpha, cv2.GaussianBlur(frame, (k, k), 0), alpha, 0)
    if bg_mode == "Solid Color":
        bg = np.full_like(frame, solid_bgr, dtype=np.uint8)
        return cv2.addWeighted(frame, 1.0 - alpha, bg, alpha, 0)
    if bg_mode == "Chroma Green Screen" and bg_img is not None:
        bg_resized = cv2.resize(bg_img, (w, h))
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array([35, 60, 60]), np.array([85, 255, 255]))
        fg = cv2.bitwise_and(frame, frame, mask=cv2.bitwise_not(mask))
        bg = cv2.bitwise_and(bg_resized, bg_resized, mask=mask)
        return cv2.add(fg, bg)
    if bg_mode == "Image Blend" and bg_img is not None:
        return cv2.addWeighted(frame, 1.0 - alpha, cv2.resize(bg_img, (w, h)), alpha, 0)
    return frame


def apply_ai_model(frame: np.ndarray, ai_mode: str, face_cascade=None) -> np.ndarray:
    if ai_mode == "None":
        return frame
    if ai_mode == "Face Tracking Box" and face_cascade is not None:
        out = frame.copy()
        gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
        for (x, y, fw, fh) in face_cascade.detectMultiScale(gray, 1.2, 5, minSize=(40, 40)):
            cv2.rectangle(out, (x, y), (x + fw, y + fh), (0, 255, 180), 2)
            cv2.putText(out, "AI FACE LOCK", (x, max(20, y - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 180), 2)
        return out
    if ai_mode == "3D Stylize AI":
        return cv2.stylization(frame, sigma_s=60, sigma_r=0.45)
    if ai_mode == "AI Detail Enhance":
        return cv2.detailEnhance(frame, sigma_s=15, sigma_r=0.2)
    if ai_mode == "AI Color Sketch":
        _, color_sketch = cv2.pencilSketch(frame, sigma_s=50, sigma_r=0.07, shade_factor=0.05)
        return color_sketch
    if ai_mode == "3D Wireframe Glow":
        edges = cv2.Canny(frame, 70, 150)
        glow = np.zeros_like(frame)
        glow[:, :, 0] = edges
        glow[:, :, 1] = edges
        return cv2.addWeighted(frame, 0.45, glow, 0.85, 0)
    return frame


def draw_text_overlay(frame: np.ndarray, text: str, x: int = 24, y: int = 48, scale: float = 0.9) -> np.ndarray:
    if not text:
        return frame
    out = frame.copy()
    cv2.putText(out, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(out, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), 2, cv2.LINE_AA)
    return out


def draw_identity_badge(frame: np.ndarray, name: str, role: str) -> np.ndarray:
    if not name and not role:
        return frame
    out = frame.copy()
    h, w = out.shape[:2]
    box_w, box_h = min(w - 40, 340), 64
    x1, y1 = 18, h - box_h - 18
    x2, y2 = x1 + box_w, y1 + box_h
    overlay = out.copy()
    cv2.rectangle(overlay, (x1, y1), (x2, y2), (24, 30, 42), -1)
    cv2.addWeighted(overlay, 0.78, out, 0.22, 0, out)
    cv2.rectangle(out, (x1, y1), (x1 + 6, y2), (0, 200, 120), -1)
    if name:
        cv2.putText(out, name, (x1 + 16, y1 + 26), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)
    if role:
        cv2.putText(out, role, (x1 + 16, y1 + 48), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (190, 220, 255), 1, cv2.LINE_AA)
    return out
