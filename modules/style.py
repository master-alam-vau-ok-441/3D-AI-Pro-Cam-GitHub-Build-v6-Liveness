STUDIO_QSS = """
QMainWindow, QWidget {
    background-color: #15181e;
    color: #e6e9ef;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}
QFrame {
    background-color: #1d2129;
    border: 1px solid #2b313c;
    border-radius: 6px;
}
QPushButton {
    background-color: #262b35;
    color: #e6e9ef;
    border: 1px solid #353c49;
    border-radius: 5px;
    padding: 6px 12px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #323946;
    border-color: #4b5568;
}
QPushButton:checked {
    background-color: #1976d2;
    border-color: #42a5f5;
    color: #ffffff;
}
QListWidget, QComboBox, QLineEdit, QTextEdit, QSpinBox {
    background-color: #12151a;
    color: #e6e9ef;
    border: 1px solid #2f3642;
    border-radius: 4px;
    padding: 4px;
}
QTabWidget::pane {
    border: 1px solid #2b313c;
    background-color: #1d2129;
    border-radius: 4px;
}
QTabBar::tab {
    background-color: #20252e;
    color: #aeb6c4;
    padding: 7px 14px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background-color: #1976d2;
    color: #ffffff;
    font-weight: bold;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #2c3340;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #42a5f5;
    width: 14px;
    margin: -4px 0;
    border-radius: 7px;
}
"""
