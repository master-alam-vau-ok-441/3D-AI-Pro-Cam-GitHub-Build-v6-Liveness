import sys
import os
import json
import time
import shutil
import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QGridLayout, QListWidget, QSlider, QTabWidget,
    QFileDialog, QFrame, QSplitter, QComboBox, QLineEdit, QMessageBox,
    QCheckBox, QStackedWidget, QSpinBox, QTextEdit
)

from modules.effects import (
    EFFECT_LIST, apply_effect, animate_image_to_frame,
    apply_background, apply_ai_model, draw_text_overlay, draw_identity_badge
)
from modules.style import STUDIO_QSS
from modules.liveness import LivenessVerifier

try:
    import pyvirtualcam
    HAS_VIRTUAL_CAM = True
except ImportError:
    HAS_VIRTUAL_CAM = False


def cv_to_pixmap(frame: np.ndarray, target_size: QSize | None = None) -> QPixmap:
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    h, w, ch = rgb.shape
    qimg = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888)
    pixmap = QPixmap.fromImage(qimg)
    if target_size and target_size.width() > 0 and target_size.height() > 0:
        pixmap = pixmap.scaled(target_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return pixmap


class AIProCamApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("3D AI Pro Cam Studio")
        self.resize(1440, 880)

        for folder in ("gallery_media", "captures", "profiles"):
            os.makedirs(folder, exist_ok=True)

        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )

        self.cap = None
        self.camera_index = 0
        self.video_cap = None
        self.vcam = None
        self.writer = None
        self.is_playing = True
        self.is_recording = False
        self.last_frame = None

        self.effect_mode = "Normal"
        self.ai_mode = "None"
        self.bg_mode = "None"
        self.bg_image = None
        self.bg_alpha = 0.35
        self.bg_solid_bgr = (0, 255, 0)
        self.bg_blur = 21

        self.source_image = None
        self.motion_enabled = False
        self.motion_mode = "Orbit 3D"
        self.motion_speed = 0.06
        self.motion_phase = 0.0

        self.slot_images = [None, None, None, None]
        self.overlay_text = ""
        self.draw_enabled = False
        self.brightness = 0
        self.contrast = 1.0
        self.playlist_items = []
        self.timeline_pos = 0
        self.timeline_max = 30

        self.id_name = ""
        self.id_role = ""
        self.id_show_badge = False
        self.liveness = LivenessVerifier()
        self.liveness_hud = True
        self.profiles_file = os.path.join("profiles", "identities.json")
        self.profiles = self._load_profiles()

        self._init_ui()
        self._refresh_gallery()
        self._refresh_profiles_list()
        self._init_camera(0)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_frame)
        self.timer.start(33)

    def _init_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # Top Toolbar
        top_bar = QHBoxLayout()
        brand = QLabel("3D AI Pro Cam")
        brand.setStyleSheet(
            "background:#c62828; color:white; font-weight:bold; "
            "padding:8px 16px; border-radius:6px; font-size:15px;"
        )
        top_bar.addWidget(brand)

        self.nav_buttons = []
        nav_labels = [
            "Background", "IMG To VID", "3D Models",
            "Gallery", "CAM Effect", "LIVE CAM", "IDENTITY HUB", "LIVE VERIFY"
        ]
        for idx, label in enumerate(nav_labels):
            btn = QPushButton(label)
            btn.setMinimumHeight(38)
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked=False, i=idx: self._switch_module(i))
            top_bar.addWidget(btn)
            self.nav_buttons.append(btn)
        main_layout.addLayout(top_bar)

        # Center Splitter
        splitter = QSplitter(Qt.Horizontal)

        left_frame = QFrame()
        left_layout = QVBoxLayout(left_frame)
        self.main_preview = QLabel("Main Stage")
        self.main_preview.setAlignment(Qt.AlignCenter)
        self.main_preview.setMinimumSize(600, 400)
        self.main_preview.setStyleSheet("background:#0f1116; color:#9aa4b2; border:none;")
        left_layout.addWidget(self.main_preview, stretch=1)

        stage_controls = QHBoxLayout()
        btn_snap = QPushButton("Snapshot")
        btn_snap.clicked.connect(self._take_snapshot)
        stage_controls.addWidget(btn_snap)

        self.btn_record = QPushButton("Start REC")
        self.btn_record.setCheckable(True)
        self.btn_record.clicked.connect(self._toggle_recording)
        stage_controls.addWidget(self.btn_record)

        self.btn_on_air = QPushButton("ON AIR")
        self.btn_on_air.setCheckable(True)
        self.btn_on_air.setChecked(True)
        stage_controls.addWidget(self.btn_on_air)

        self.btn_vcam = QPushButton("Virtual Cam")
        self.btn_vcam.setCheckable(True)
        self.btn_vcam.clicked.connect(self._toggle_virtual_cam)
        stage_controls.addWidget(self.btn_vcam)
        left_layout.addLayout(stage_controls)
        splitter.addWidget(left_frame)

        mid_frame = QFrame()
        mid_layout = QGridLayout(mid_frame)
        mid_layout.setSpacing(6)
        self.live_slot = QLabel("LIVE")
        self.live_slot.setAlignment(Qt.AlignCenter)
        self.live_slot.setMinimumSize(140, 110)
        self.live_slot.setStyleSheet("background:#11151c; color:#7CFC00; border:2px solid #2e7d32;")
        mid_layout.addWidget(self.live_slot, 0, 0)

        self.cam_slot = QLabel("CAM")
        self.cam_slot.setAlignment(Qt.AlignCenter)
        self.cam_slot.setMinimumSize(140, 110)
        self.cam_slot.setStyleSheet("background:#11151c; color:#cbd5e1; border:1px solid #334155;")
        mid_layout.addWidget(self.cam_slot, 0, 1)

        self.extra_slots = []
        for idx in range(4):
            slot = QPushButton("+")
            slot.setMinimumSize(140, 110)
            slot.setStyleSheet("font-size:20px;")
            slot.clicked.connect(lambda checked=False, i=idx: self._load_slot(i))
            r, c = divmod(idx, 2)
            mid_layout.addWidget(slot, r + 1, c)
            self.extra_slots.append(slot)
        splitter.addWidget(mid_frame)

        self.module_stack = QStackedWidget()
        self.module_stack.setMinimumWidth(320)
        self.module_stack.addWidget(self._build_background_panel())
        self.module_stack.addWidget(self._build_img2vid_panel())
        self.module_stack.addWidget(self._build_ai_model_panel())
        self.module_stack.addWidget(self._build_gallery_panel())
        self.module_stack.addWidget(self._build_cam_effect_panel())
        self.module_stack.addWidget(self._build_live_cam_panel())
        self.module_stack.addWidget(self._build_identity_hub_panel())
        self.module_stack.addWidget(self._build_liveness_panel())
        splitter.addWidget(self.module_stack)
        splitter.setSizes([660, 410, 350])
        main_layout.addWidget(splitter, stretch=1)

        # Bottom Tabs
        bottom_tabs = QTabWidget()

        img_tab = QWidget()
        img_layout = QHBoxLayout(img_tab)
        img_layout.addWidget(QLabel("Brightness:"))
        b_slider = QSlider(Qt.Horizontal)
        b_slider.setRange(-100, 100)
        b_slider.valueChanged.connect(lambda v: setattr(self, "brightness", v))
        img_layout.addWidget(b_slider)
        img_layout.addWidget(QLabel("Contrast:"))
        c_slider = QSlider(Qt.Horizontal)
        c_slider.setRange(5, 25)
        c_slider.setValue(10)
        c_slider.valueChanged.connect(lambda v: setattr(self, "contrast", v / 10.0))
        img_layout.addWidget(c_slider)
        bottom_tabs.addTab(img_tab, "Image")

        audio_tab = QWidget()
        a_layout = QHBoxLayout(audio_tab)
        a_layout.addWidget(QLabel("Mic Gain:"))
        a_slider = QSlider(Qt.Horizontal)
        a_slider.setRange(0, 100)
        a_slider.setValue(80)
        a_layout.addWidget(a_slider)
        a_layout.addWidget(QCheckBox("Mute Microphone"))
        bottom_tabs.addTab(audio_tab, "Audio")

        pl_tab = QWidget()
        pl_layout = QVBoxLayout(pl_tab)
        transport = QHBoxLayout()
        self.play_btn = QPushButton("Pause")
        self.play_btn.clicked.connect(self._toggle_play)
        transport.addWidget(self.play_btn)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, self.timeline_max)
        self.slider.valueChanged.connect(self._on_slider_change)
        transport.addWidget(self.slider, stretch=1)
        self.time_label = QLabel("0:00:00 / 0:00:30")
        transport.addWidget(self.time_label)
        pl_layout.addLayout(transport)

        row = QHBoxLayout()
        self.playlist_widget = QListWidget()
        self.playlist_widget.setMaximumHeight(80)
        self.playlist_widget.itemDoubleClicked.connect(self._play_selected_media)
        row.addWidget(self.playlist_widget, stretch=1)
        add_btn = QPushButton("+ Add Media")
        add_btn.clicked.connect(self._add_to_playlist)
        row.addWidget(add_btn)
        pl_layout.addLayout(row)
        bottom_tabs.addTab(pl_tab, "Playlist")

        trans_tab = QWidget()
        tr_layout = QHBoxLayout(trans_tab)
        tr_layout.addWidget(QLabel("Transition:"))
        tr_combo = QComboBox()
        tr_combo.addItems(["Cut", "Fade", "Slide Left", "Slide Right", "Zoom"])
        tr_layout.addWidget(tr_combo)
        tr_layout.addStretch()
        bottom_tabs.addTab(trans_tab, "Trans")

        text_tab = QWidget()
        tx_layout = QHBoxLayout(text_tab)
        tx_layout.addWidget(QLabel("Live Text:"))
        tx_input = QLineEdit()
        tx_input.setPlaceholderText("Type overlay text...")
        tx_input.textChanged.connect(lambda t: setattr(self, "overlay_text", t))
        tx_layout.addWidget(tx_input)
        bottom_tabs.addTab(text_tab, "Text")

        draw_tab = QWidget()
        d_layout = QHBoxLayout(draw_tab)
        d_chk = QCheckBox("Draw Live Frame Border")
        d_chk.toggled.connect(lambda s: setattr(self, "draw_enabled", s))
        d_layout.addWidget(d_chk)
        d_layout.addStretch()
        bottom_tabs.addTab(draw_tab, "Draw")

        time_tab = QWidget()
        tm_layout = QHBoxLayout(time_tab)
        self.show_clock_chk = QCheckBox("Show Live Date & Clock")
        tm_layout.addWidget(self.show_clock_chk)
        tm_layout.addStretch()
        bottom_tabs.addTab(time_tab, "Time")

        bottom_tabs.setCurrentIndex(2)
        bottom_tabs.setMaximumHeight(200)
        main_layout.addWidget(bottom_tabs)
        self._switch_module(0)

    def _switch_module(self, idx: int):
        self.module_stack.setCurrentIndex(idx)
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == idx)

    def _build_background_panel(self) -> QWidget:
        w = QFrame()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("<b>Background Studio</b>"))
        mode_combo = QComboBox()
        mode_combo.addItems(["None", "Blur Background", "Solid Color", "Image Blend", "Chroma Green Screen"])
        mode_combo.currentTextChanged.connect(lambda m: setattr(self, "bg_mode", m))
        l.addWidget(QLabel("Mode:"))
        l.addWidget(mode_combo)
        btn_load = QPushButton("Load Background Image")
        btn_load.clicked.connect(self._load_background)
        l.addWidget(btn_load)
        btn_clear = QPushButton("Clear Background")
        btn_clear.clicked.connect(lambda: (setattr(self, "bg_image", None), setattr(self, "bg_mode", "None")))
        l.addWidget(btn_clear)
        l.addWidget(QLabel("Solid Color Preset:"))
        color_row = QHBoxLayout()
        for cname, bgr in [("Green", (0, 255, 0)), ("Blue", (255, 100, 0)), ("Dark", (25, 25, 25)), ("White", (245, 245, 245))]:
            b = QPushButton(cname)
            b.clicked.connect(lambda _, c=bgr: (setattr(self, "bg_solid_bgr", c), setattr(self, "bg_mode", "Solid Color")))
            color_row.addWidget(b)
        l.addLayout(color_row)
        l.addWidget(QLabel("Blend / Opacity:"))
        alpha_sl = QSlider(Qt.Horizontal)
        alpha_sl.setRange(0, 100)
        alpha_sl.setValue(35)
        alpha_sl.valueChanged.connect(lambda v: setattr(self, "bg_alpha", v / 100.0))
        l.addWidget(alpha_sl)
        l.addWidget(QLabel("Blur Strength:"))
        blur_sl = QSlider(Qt.Horizontal)
        blur_sl.setRange(3, 51)
        blur_sl.setValue(21)
        blur_sl.valueChanged.connect(lambda v: setattr(self, "bg_blur", v))
        l.addWidget(blur_sl)
        l.addStretch()
        return w

    def _build_img2vid_panel(self) -> QWidget:
        w = QFrame()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("<b>IMG To VID (3D Motion)</b>"))
        btn_img = QPushButton("Load Image to Animate")
        btn_img.clicked.connect(self._load_source_image)
        l.addWidget(btn_img)
        chk_motion = QCheckBox("Enable 3D Motion Animation")
        chk_motion.toggled.connect(lambda s: setattr(self, "motion_enabled", s))
        l.addWidget(chk_motion)
        l.addWidget(QLabel("Motion Direction:"))
        m_combo = QComboBox()
        m_combo.addItems(["Orbit 3D", "Pan Right", "Pan Left", "Pan Up", "Pan Down", "Rotate Right", "Rotate Left", "Zoom Pulse", "Tilt Sway"])
        m_combo.currentTextChanged.connect(lambda m: setattr(self, "motion_mode", m))
        l.addWidget(m_combo)
        l.addWidget(QLabel("Animation Speed:"))
        sp_sl = QSlider(Qt.Horizontal)
        sp_sl.setRange(1, 20)
        sp_sl.setValue(6)
        sp_sl.valueChanged.connect(lambda v: setattr(self, "motion_speed", v / 100.0))
        l.addWidget(sp_sl)
        btn_export = QPushButton("Export 5s Video (MP4)")
        btn_export.clicked.connect(self._export_img2vid)
        l.addWidget(btn_export)
        btn_clear_src = QPushButton("Return to Live Webcam")
        btn_clear_src.clicked.connect(self._clear_source)
        l.addWidget(btn_clear_src)
        l.addStretch()
        return w

    def _build_ai_model_panel(self) -> QWidget:
        w = QFrame()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("<b>AI Model & 3D Studio</b>"))
        ai_list = QListWidget()
        for m in ["None", "Face Tracking Box", "3D Stylize AI", "AI Detail Enhance", "AI Color Sketch", "3D Wireframe Glow"]:
            ai_list.addItem(m)
        ai_list.currentTextChanged.connect(lambda m: setattr(self, "ai_mode", m))
        l.addWidget(ai_list)
        return w

    def _build_gallery_panel(self) -> QWidget:
        w = QFrame()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("<b>Gallery Manager</b>"))
        self.gallery_list = QListWidget()
        self.gallery_list.itemDoubleClicked.connect(self._open_gallery_item)
        l.addWidget(self.gallery_list)
        row1 = QHBoxLayout()
        btn_imp = QPushButton("Import")
        btn_imp.clicked.connect(self._import_to_gallery)
        row1.addWidget(btn_imp)
        btn_use = QPushButton("Send to Stage")
        btn_use.clicked.connect(lambda: self._open_gallery_item(self.gallery_list.currentItem()))
        row1.addWidget(btn_use)
        l.addLayout(row1)
        row2 = QHBoxLayout()
        btn_pl = QPushButton("Add to Playlist")
        btn_pl.clicked.connect(self._send_gallery_to_playlist)
        row2.addWidget(btn_pl)
        btn_del = QPushButton("Delete")
        btn_del.clicked.connect(self._delete_gallery_item)
        row2.addWidget(btn_del)
        l.addLayout(row2)
        return w

    def _build_cam_effect_panel(self) -> QWidget:
        w = QFrame()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("<b>All Camera Effects (16)</b>"))
        self.effect_list_widget = QListWidget()
        for eff in EFFECT_LIST:
            self.effect_list_widget.addItem(eff)
        self.effect_list_widget.currentTextChanged.connect(lambda e: setattr(self, "effect_mode", e))
        l.addWidget(self.effect_list_widget)
        btn_reset = QPushButton("Reset to Normal")
        btn_reset.clicked.connect(lambda: self.effect_list_widget.setCurrentRow(0))
        l.addWidget(btn_reset)
        return w

    def _build_live_cam_panel(self) -> QWidget:
        w = QFrame()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("<b>Live Webcam Controls</b>"))
        row = QHBoxLayout()
        row.addWidget(QLabel("Camera Index:"))
        self.cam_spin = QSpinBox()
        self.cam_spin.setRange(0, 5)
        row.addWidget(self.cam_spin)
        btn_switch = QPushButton("Connect")
        btn_switch.clicked.connect(lambda: self._init_camera(self.cam_spin.value()))
        row.addWidget(btn_switch)
        l.addLayout(row)
        btn_toggle = QPushButton("Start / Stop Webcam")
        btn_toggle.clicked.connect(self._toggle_camera)
        l.addWidget(btn_toggle)
        btn_vcam2 = QPushButton("Toggle Virtual Camera (OBS)")
        btn_vcam2.clicked.connect(lambda: self.btn_vcam.click())
        l.addWidget(btn_vcam2)
        btn_rec2 = QPushButton("Start / Stop MP4 Recording")
        btn_rec2.clicked.connect(lambda: self.btn_record.click())
        l.addWidget(btn_rec2)
        l.addStretch()
        return w

    def _build_identity_hub_panel(self) -> QWidget:
        w = QFrame()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("<b>Identity Hub (Profiles)</b>"))
        self.profiles_list = QListWidget()
        self.profiles_list.currentRowChanged.connect(self._select_profile)
        l.addWidget(self.profiles_list)
        l.addWidget(QLabel("Display Name:"))
        self.id_name_in = QLineEdit()
        self.id_name_in.textChanged.connect(lambda t: setattr(self, "id_name", t))
        l.addWidget(self.id_name_in)
        l.addWidget(QLabel("Title / Role:"))
        self.id_role_in = QLineEdit()
        self.id_role_in.textChanged.connect(lambda t: setattr(self, "id_role", t))
        l.addWidget(self.id_role_in)
        l.addWidget(QLabel("Notes:"))
        self.id_notes_in = QTextEdit()
        self.id_notes_in.setMaximumHeight(65)
        l.addWidget(self.id_notes_in)
        chk = QCheckBox("Show Identity Badge on Live Video")
        chk.toggled.connect(lambda s: setattr(self, "id_show_badge", s))
        l.addWidget(chk)
        row = QHBoxLayout()
        btn_save = QPushButton("Save Profile")
        btn_save.clicked.connect(self._save_profile)
        row.addWidget(btn_save)
        btn_del = QPushButton("Delete")
        btn_del.clicked.connect(self._delete_profile)
        row.addWidget(btn_del)
        l.addLayout(row)
        return w


    def _build_liveness_panel(self) -> QWidget:
        w = QFrame()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("<b>Auto Cam Live Verification</b>"))
        l.addWidget(QLabel("1. Straight Still -> 2. Look Down -> 3. Turn Left -> 4. Look Up"))

        btn_load = QPushButton("Load Subject Photo")
        btn_load.clicked.connect(self._load_liveness_subject)
        l.addWidget(btn_load)

        self.chk_liveness_loop = QCheckBox("Loop Verification Cycle")
        self.chk_liveness_loop.setChecked(True)
        l.addWidget(self.chk_liveness_loop)

        self.chk_liveness_hud = QCheckBox("Show Verification HUD & Bar")
        self.chk_liveness_hud.setChecked(True)
        self.chk_liveness_hud.toggled.connect(lambda s: setattr(self, "liveness_hud", s))
        l.addWidget(self.chk_liveness_hud)

        row_dur = QHBoxLayout()
        row_dur.addWidget(QLabel("Step Sec:"))
        self.spin_step_sec = QSpinBox()
        self.spin_step_sec.setRange(1, 10)
        self.spin_step_sec.setValue(2)
        row_dur.addWidget(self.spin_step_sec)
        l.addLayout(row_dur)

        row_btn = QHBoxLayout()
        btn_start = QPushButton("Start Auto Cam")
        btn_start.clicked.connect(self._start_liveness)
        row_btn.addWidget(btn_start)

        btn_stop = QPushButton("Stop")
        btn_stop.clicked.connect(self._stop_liveness)
        row_btn.addWidget(btn_stop)
        l.addLayout(row_btn)

        self.lbl_liveness_status = QLabel("Status: IDLE")
        l.addWidget(self.lbl_liveness_status)
        l.addStretch()
        return w

    def _load_liveness_subject(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Subject Photo", "", "Images (*.png *.jpg *.jpeg)")
        if path:
            self._clear_source()
            self.source_image = cv2.imread(path)

    def _start_liveness(self):
        if self.source_image is None and self.last_frame is not None:
            self.source_image = self.last_frame.copy()
        sec = float(self.spin_step_sec.value())
        self.liveness.steps = [
            ("Straight Still", "LOOK STRAIGHT", sec),
            ("Look Down", "LOOK DOWN", sec),
            ("Turn Left", "TURN LEFT", sec),
            ("Look Up", "LOOK UP", sec),
        ]
        self.liveness.start(loop=self.chk_liveness_loop.isChecked())
        self.lbl_liveness_status.setText("Status: RUNNING")

    def _stop_liveness(self):
        self.liveness.stop()
        self.lbl_liveness_status.setText("Status: STOPPED")

    def _init_camera(self, index: int = 0):
        if self.cap is not None:
            self.cap.release()
        self.camera_index = index
        self.cap = cv2.VideoCapture(index)
        if not self.cap.isOpened():
            self.cap = None

    def _toggle_camera(self):
        if self.cap is None:
            self._init_camera(self.camera_index)
        else:
            self.cap.release()
            self.cap = None

    def _clear_source(self):
        self.source_image = None
        if self.video_cap is not None:
            self.video_cap.release()
            self.video_cap = None

    def _toggle_play(self):
        self.is_playing = not self.is_playing
        self.play_btn.setText("Pause" if self.is_playing else "Play")

    def _load_background(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Background", "", "Images (*.png *.jpg *.jpeg)")
        if path:
            self.bg_image = cv2.imread(path)
            if self.bg_mode == "None":
                self.bg_mode = "Image Blend"

    def _load_source_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Image", "", "Images (*.png *.jpg *.jpeg)")
        if path:
            self._clear_source()
            self.source_image = cv2.imread(path)
            self._add_item_to_playlist(path)

    def _export_img2vid(self):
        if self.source_image is None:
            QMessageBox.warning(self, "IMG To VID", "Load an image first.")
            return
        fname = os.path.join("captures", f"img2vid_{int(time.time())}.mp4")
        vw = cv2.VideoWriter(fname, cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (640, 480))
        phase = 0.0
        for _ in range(150):
            vw.write(animate_image_to_frame(self.source_image, self.motion_mode, phase, 640, 480))
            phase += self.motion_speed
        vw.release()
        QMessageBox.information(self, "Export Complete", f"Saved 5s video to {fname}")

    def _load_slot(self, idx: int):
        path, _ = QFileDialog.getOpenFileName(self, f"Select Slot {idx+1}", "", "Images (*.png *.jpg *.jpeg)")
        if path:
            img = cv2.imread(path)
            if img is not None:
                self.slot_images[idx] = img
                self.extra_slots[idx].setText(os.path.basename(path)[:12])
                self._clear_source()
                self.source_image = img

    def _add_to_playlist(self):
        path, _ = QFileDialog.getOpenFileName(self, "Add Media", "", "Media (*.png *.jpg *.jpeg *.mp4 *.avi)")
        if path:
            self._add_item_to_playlist(path)

    def _add_item_to_playlist(self, path: str):
        self.playlist_items.append(path)
        self.playlist_widget.addItem(os.path.basename(path))

    def _play_selected_media(self, item):
        row = self.playlist_widget.row(item)
        if 0 <= row < len(self.playlist_items):
            self._open_media_path(self.playlist_items[row])

    def _open_media_path(self, path: str):
        self._clear_source()
        if path.lower().endswith((".mp4", ".avi")):
            self.video_cap = cv2.VideoCapture(path)
        else:
            self.source_image = cv2.imread(path)

    def _refresh_gallery(self):
        self.gallery_list.clear()
        for f in sorted(os.listdir("gallery_media")):
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".mp4", ".avi")):
                self.gallery_list.addItem(f)

    def _import_to_gallery(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Media", "", "Media (*.png *.jpg *.jpeg *.mp4 *.avi)")
        if path:
            dest = os.path.join("gallery_media", os.path.basename(path))
            if os.path.abspath(path) != os.path.abspath(dest):
                shutil.copy2(path, dest)
            self._refresh_gallery()

    def _open_gallery_item(self, item):
        if item is not None:
            self._open_media_path(os.path.join("gallery_media", item.text()))

    def _send_gallery_to_playlist(self):
        item = self.gallery_list.currentItem()
        if item:
            self._add_item_to_playlist(os.path.join("gallery_media", item.text()))

    def _delete_gallery_item(self):
        item = self.gallery_list.currentItem()
        if item:
            p = os.path.join("gallery_media", item.text())
            if os.path.exists(p):
                os.remove(p)
            self._refresh_gallery()

    def _load_profiles(self):
        if os.path.exists(self.profiles_file):
            try:
                with open(self.profiles_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return []
        return []

    def _save_profiles_disk(self):
        with open(self.profiles_file, "w", encoding="utf-8") as f:
            json.dump(self.profiles, f, ensure_ascii=False, indent=2)

    def _refresh_profiles_list(self):
        self.profiles_list.clear()
        for p in self.profiles:
            self.profiles_list.addItem(p.get("name", "Unnamed"))

    def _save_profile(self):
        name = self.id_name_in.text().strip()
        if not name:
            QMessageBox.warning(self, "Identity Hub", "Enter a Display Name.")
            return
        self.profiles.append({
            "name": name,
            "role": self.id_role_in.text().strip(),
            "notes": self.id_notes_in.toPlainText().strip(),
        })
        self._save_profiles_disk()
        self._refresh_profiles_list()

    def _select_profile(self, row: int):
        if 0 <= row < len(self.profiles):
            p = self.profiles[row]
            self.id_name_in.setText(p.get("name", ""))
            self.id_role_in.setText(p.get("role", ""))
            self.id_notes_in.setPlainText(p.get("notes", ""))

    def _delete_profile(self):
        row = self.profiles_list.currentRow()
        if 0 <= row < len(self.profiles):
            self.profiles.pop(row)
            self._save_profiles_disk()
            self._refresh_profiles_list()

    def _on_slider_change(self, val: int):
        self.timeline_pos = val
        self.time_label.setText(f"0:00:{val:02d} / 0:00:{self.timeline_max:02d}")

    def _take_snapshot(self):
        if self.last_frame is not None:
            fname = os.path.join("captures", f"snap_{int(time.time())}.png")
            cv2.imwrite(fname, self.last_frame)
            QMessageBox.information(self, "Snapshot", f"Saved to {fname}")

    def _toggle_recording(self, checked: bool):
        if checked:
            fname = os.path.join("captures", f"rec_{int(time.time())}.mp4")
            self.writer = cv2.VideoWriter(fname, cv2.VideoWriter_fourcc(*"mp4v"), 20.0, (640, 480))
            self.is_recording = True
            self.btn_record.setText("Stop REC")
        else:
            self.is_recording = False
            if self.writer is not None:
                self.writer.release()
                self.writer = None
            self.btn_record.setText("Start REC")

    def _toggle_virtual_cam(self, checked: bool):
        if not HAS_VIRTUAL_CAM:
            QMessageBox.warning(self, "Virtual Cam", "Install pyvirtualcam + OBS Virtual Camera first.")
            self.btn_vcam.setChecked(False)
            return
        if checked:
            try:
                self.vcam = pyvirtualcam.Camera(width=640, height=480, fps=30)
            except Exception as e:
                QMessageBox.warning(self, "Virtual Cam Error", str(e))
                self.btn_vcam.setChecked(False)
        else:
            if self.vcam is not None:
                self.vcam.close()
                self.vcam = None

    def _update_frame(self):
        cam_frame = None
        if self.cap is not None and self.is_playing:
            ret, frame = self.cap.read()
            if ret:
                cam_frame = apply_effect(frame, self.effect_mode)

        if cam_frame is None:
            cam_frame = np.zeros((360, 480, 3), dtype=np.uint8)
            cv2.putText(cam_frame, "NO WEBCAM", (130, 190), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (200, 200, 200), 2)

        if self.video_cap is not None and self.is_playing:
            ret, vframe = self.video_cap.read()
            if ret:
                main_frame = vframe
            else:
                self.video_cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                main_frame = cam_frame.copy()
        elif self.source_image is not None:
            if self.liveness.active:
                main_frame = self.liveness.render_frame(
                    self.source_image, 640, 480, show_hud=self.liveness_hud
                )
                if hasattr(self, "lbl_liveness_status"):
                    self.lbl_liveness_status.setText(f"Status: {self.liveness.status_text}")
            elif self.motion_enabled:
                self.motion_phase += self.motion_speed
                main_frame = animate_image_to_frame(self.source_image, self.motion_mode, self.motion_phase, 640, 480)
            else:
                main_frame = self.source_image.copy()
        else:
            main_frame = cam_frame.copy()

        main_frame = apply_effect(main_frame, self.effect_mode)
        main_frame = apply_ai_model(main_frame, self.ai_mode, self.face_cascade)
        main_frame = apply_background(main_frame, self.bg_image, self.bg_mode, self.bg_alpha, self.bg_solid_bgr, self.bg_blur)
        main_frame = cv2.convertScaleAbs(main_frame, alpha=self.contrast, beta=self.brightness)

        if self.draw_enabled:
            h, w = main_frame.shape[:2]
            cv2.rectangle(main_frame, (10, 10), (w - 10, h - 10), (0, 255, 120), 4)
        if self.overlay_text:
            main_frame = draw_text_overlay(main_frame, self.overlay_text)
        if self.show_clock_chk.isChecked():
            main_frame = draw_text_overlay(main_frame, time.strftime("%Y-%m-%d %H:%M:%S"), x=24, y=38, scale=0.65)
        if self.id_show_badge:
            main_frame = draw_identity_badge(main_frame, self.id_name, self.id_role)

        self.last_frame = main_frame.copy()
        if self.is_recording and self.writer is not None:
            self.writer.write(cv2.resize(main_frame, (640, 480)))
        if self.vcam is not None and self.btn_on_air.isChecked():
            self.vcam.send(cv2.cvtColor(cv2.resize(main_frame, (640, 480)), cv2.COLOR_BGR2RGB))

        self.main_preview.setPixmap(cv_to_pixmap(main_frame, self.main_preview.size()))
        self.live_slot.setPixmap(cv_to_pixmap(main_frame, self.live_slot.size()))
        self.cam_slot.setPixmap(cv_to_pixmap(cam_frame, self.cam_slot.size()))

        if self.is_playing:
            self.timeline_pos = (self.timeline_pos + 1) % (self.timeline_max + 1)
            self.slider.blockSignals(True)
            self.slider.setValue(self.timeline_pos)
            self.slider.blockSignals(False)
            self.time_label.setText(f"0:00:{self.timeline_pos:02d} / 0:00:{self.timeline_max:02d}")

    def closeEvent(self, event):
        for res in (self.cap, self.video_cap, self.writer):
            if res is not None:
                res.release()
        if self.vcam is not None:
            self.vcam.close()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet(STUDIO_QSS)
    win = AIProCamApp()
    win.show()
    sys.exit(app.exec())
