DARK_THEME_QSS = """
QWidget {
    font-family: 'Segoe UI', 'Inter', sans-serif;
    color: #F1F5F9;
}

QFrame#MainContainer {
    background-color: rgba(14, 22, 33, 0.84);
    border: 1px solid rgba(56, 189, 248, 0.25);
    border-radius: 18px;
}

QFrame#PillContainer {
    background-color: rgba(23, 33, 43, 0.90);
    border: 1px solid #2B3B4E;
    border-radius: 22px;
}

QFrame#Card {
    background-color: rgba(23, 33, 43, 0.78);
    border: 1px solid rgba(34, 48, 63, 0.90);
    border-radius: 14px;
}

QFrame#Card:hover {
    border: 1px solid #2AABEE;
}

QLabel#TitleLabel {
    font-size: 15px;
    font-weight: 700;
    color: #FFFFFF;
}

QLabel#SubtitleLabel {
    font-size: 11px;
    color: #8E9FAD;
}

QLabel#SectionTitle {
    font-size: 12px;
    font-weight: 700;
    color: #2AABEE;
    letter-spacing: 0.5px;
}

QLabel#CardTitle {
    font-size: 13px;
    font-weight: 700;
    color: #FFFFFF;
}

QLabel#CardDesc {
    font-size: 11px;
    color: #94A3B8;
}

QLabel#GaugeValue {
    font-size: 16px;
    font-weight: 700;
    color: #FFFFFF;
}

QLabel#BodyText {
    font-size: 12px;
    color: #CBD5E1;
}

QLabel#InfoText {
    font-size: 11px;
    color: #E2E8F0;
}

QPushButton#NavTab {
    background-color: transparent;
    color: #8E9FAD;
    border: none;
    border-radius: 10px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#NavTab:checked {
    background-color: #2AABEE;
    color: #FFFFFF;
}

QPushButton#NavTab:disabled {
    color: #475569;
}

QPushButton#IconBtn {
    background-color: #22303F;
    color: #E2E8F0;
    border: none;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 700;
    padding: 4px 9px;
}

QPushButton#IconBtn:hover {
    background-color: #2AABEE;
    color: #FFFFFF;
}

QPushButton#IconBtn:disabled {
    background-color: #1B2733;
    color: #64748B;
}

QPushButton#HelpBtn {
    background-color: #243447;
    color: #2AABEE;
    border: none;
    border-radius: 11px;
    font-size: 12px;
    font-weight: 700;
    min-width: 22px;
    max-width: 22px;
    min-height: 22px;
    max-height: 22px;
}

QPushButton#HelpBtn:hover {
    background-color: #2AABEE;
    color: #FFFFFF;
}

QPushButton#PrimaryBtn {
    background-color: #2AABEE;
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 9px 16px;
    font-size: 12px;
    font-weight: 700;
}

QPushButton#PrimaryBtn:hover {
    background-color: #229ED9;
}

QPushButton#PrimaryBtn:disabled {
    background-color: #334155;
    color: #64748B;
}

QCheckBox {
    font-size: 11px;
    color: #CBD5E1;
    spacing: 7px;
}

QCheckBox::indicator {
    width: 10px;
    height: 10px;
    border: 2px solid #475569;
    border-radius: 4px;
    background-color: #0E1621;
}

QCheckBox::indicator:hover {
    border: 2px solid #2AABEE;
}

QCheckBox::indicator:checked {
    width: 6px;
    height: 6px;
    border: 4px solid #2AABEE;
    border-radius: 4px;
    background-color: #FFFFFF;
}

QLineEdit#InlineEdit {
    background-color: #0E1621;
    color: #FFFFFF;
    border: 1px solid #2AABEE;
    border-radius: 8px;
    padding: 3px 8px;
    font-size: 12px;
    font-weight: 700;
}

QLineEdit#InlineEdit:focus {
    border: 1.5px solid #38BDF8;
}

QTextEdit#LogBox {
    background-color: #090E15;
    border: 1px solid #1E2C3A;
    border-radius: 10px;
    color: #38BDF8;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 11px;
    padding: 8px;
}

QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 0px 2px 0px;
}

QScrollBar::handle:vertical {
    background: #2B3B4E;
    border-radius: 3px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #2AABEE;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QMessageBox {
    background-color: #0E1621;
    color: #F1F5F9;
}

QMessageBox QLabel {
    color: #F1F5F9;
    background-color: transparent;
    font-size: 12px;
}

QMessageBox QPushButton {
    background-color: #22303F;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 6px 16px;
    min-width: 72px;
    font-size: 12px;
    font-weight: 700;
}

QMessageBox QPushButton:hover {
    background-color: #2AABEE;
    border-color: #2AABEE;
    color: #FFFFFF;
}

QMessageBox QPushButton:pressed {
    background-color: #1D8BC2;
    border-color: #1D8BC2;
    color: #FFFFFF;
}

QComboBox {
    background-color: #0F172A;
    color: #F1F5F9;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 6px 28px 6px 10px;
    font-size: 12px;
    font-weight: 600;
}

QComboBox:hover {
    border-color: #0EA5E9;
}

QComboBox:disabled {
    background-color: #1E293B;
    color: #64748B;
    border-color: #243447;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid #334155;
    border-top-right-radius: 8px;
    border-bottom-right-radius: 8px;
    background-color: #1E293B;
}

QComboBox QAbstractItemView {
    background-color: #0F172A;
    color: #F1F5F9;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 4px;
    outline: 0;
    selection-background-color: #0EA5E9;
    selection-color: #FFFFFF;
}

QComboBox QAbstractItemView::item {
    background-color: #0F172A;
    color: #F1F5F9;
    padding: 6px 10px;
    min-height: 24px;
    border-radius: 4px;
}

QComboBox QAbstractItemView::item:hover {
    background-color: #0EA5E9;
    color: #FFFFFF;
}

QComboBox QAbstractItemView::item:selected {
    background-color: #0EA5E9;
    color: #FFFFFF;
}

QProgressBar {
    background-color: #0F172A;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 7px;
    height: 16px;
    text-align: center;
    font-size: 10px;
    font-weight: 700;
}

QProgressBar::chunk {
    background-color: #0EA5E9;
    border-radius: 6px;
}
"""

LIGHT_THEME_QSS = """
QWidget {
    font-family: 'Segoe UI', 'Inter', sans-serif;
    color: #0F172A;
}

QFrame#MainContainer {
    background-color: rgba(244, 246, 249, 0.86);
    border: 1px solid rgba(203, 213, 225, 0.90);
    border-radius: 18px;
}

QFrame#PillContainer {
    background-color: rgba(255, 255, 255, 0.92);
    border: 1px solid #CBD5E1;
    border-radius: 22px;
}

QFrame#Card {
    background-color: rgba(255, 255, 255, 0.82);
    border: 1px solid rgba(226, 232, 240, 0.95);
    border-radius: 14px;
}

QFrame#Card:hover {
    border: 1px solid #2AABEE;
}

QLabel#TitleLabel {
    font-size: 15px;
    font-weight: 700;
    color: #0F172A;
}

QLabel#SubtitleLabel {
    font-size: 11px;
    color: #64748B;
}

QLabel#SectionTitle {
    font-size: 12px;
    font-weight: 700;
    color: #0284C7;
    letter-spacing: 0.5px;
}

QLabel#CardTitle {
    font-size: 13px;
    font-weight: 700;
    color: #0F172A;
}

QLabel#CardDesc {
    font-size: 11px;
    color: #475569;
}

QLabel#GaugeValue {
    font-size: 16px;
    font-weight: 700;
    color: #0F172A;
}

QLabel#BodyText {
    font-size: 12px;
    color: #334155;
}

QLabel#InfoText {
    font-size: 11px;
    color: #1E293B;
}

QPushButton#NavTab {
    background-color: #E2E8F0;
    color: #475569;
    border: none;
    border-radius: 10px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#NavTab:checked {
    background-color: #2AABEE;
    color: #FFFFFF;
}

QPushButton#NavTab:disabled {
    color: #94A3B8;
}

QPushButton#IconBtn {
    background-color: #E2E8F0;
    color: #1E293B;
    border: none;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 700;
    padding: 4px 9px;
}

QPushButton#IconBtn:hover {
    background-color: #2AABEE;
    color: #FFFFFF;
}

QPushButton#IconBtn:disabled {
    background-color: #E2E8F0;
    color: #94A3B8;
}

QPushButton#HelpBtn {
    background-color: #E0F2FE;
    color: #0284C7;
    border: none;
    border-radius: 11px;
    font-size: 12px;
    font-weight: 700;
    min-width: 22px;
    max-width: 22px;
    min-height: 22px;
    max-height: 22px;
}

QPushButton#HelpBtn:hover {
    background-color: #2AABEE;
    color: #FFFFFF;
}

QPushButton#PrimaryBtn {
    background-color: #2AABEE;
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 9px 16px;
    font-size: 12px;
    font-weight: 700;
}

QPushButton#PrimaryBtn:hover {
    background-color: #229ED9;
}

QPushButton#PrimaryBtn:disabled {
    background-color: #CBD5E1;
    color: #64748B;
}

QCheckBox {
    font-size: 11px;
    color: #334155;
    spacing: 7px;
}

QCheckBox::indicator {
    width: 10px;
    height: 10px;
    border: 2px solid #94A3B8;
    border-radius: 4px;
    background-color: #FFFFFF;
}

QCheckBox::indicator:hover {
    border: 2px solid #2AABEE;
}

QCheckBox::indicator:checked {
    width: 6px;
    height: 6px;
    border: 4px solid #2AABEE;
    border-radius: 4px;
    background-color: #FFFFFF;
}

QLineEdit#InlineEdit {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #2AABEE;
    border-radius: 8px;
    padding: 3px 8px;
    font-size: 12px;
    font-weight: 700;
}

QLineEdit#InlineEdit:focus {
    border: 1.5px solid #0284C7;
}

QTextEdit#LogBox {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 10px;
    color: #0369A1;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 11px;
    padding: 8px;
}

QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 0px 2px 0px;
}

QScrollBar::handle:vertical {
    background: #CBD5E1;
    border-radius: 3px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #2AABEE;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QMessageBox {
    background-color: #F4F6F9;
    color: #0F172A;
}

QMessageBox QLabel {
    color: #0F172A;
    background-color: transparent;
    font-size: 12px;
}

QMessageBox QPushButton {
    background-color: #E2E8F0;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 6px 16px;
    min-width: 72px;
    font-size: 12px;
    font-weight: 700;
}

QMessageBox QPushButton:hover {
    background-color: #2AABEE;
    border-color: #2AABEE;
    color: #FFFFFF;
}

QMessageBox QPushButton:pressed {
    background-color: #1D8BC2;
    border-color: #1D8BC2;
    color: #FFFFFF;
}

QComboBox {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 6px 28px 6px 10px;
    font-size: 12px;
    font-weight: 600;
}

QComboBox:hover {
    border-color: #0EA5E9;
}

QComboBox:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid #CBD5E1;
    border-top-right-radius: 8px;
    border-bottom-right-radius: 8px;
    background-color: #F8FAFC;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 4px;
    outline: 0;
    selection-background-color: #0EA5E9;
    selection-color: #FFFFFF;
}

QComboBox QAbstractItemView::item {
    background-color: #FFFFFF;
    color: #0F172A;
    padding: 6px 10px;
    min-height: 24px;
    border-radius: 4px;
}

QComboBox QAbstractItemView::item:hover {
    background-color: #0EA5E9;
    color: #FFFFFF;
}

QComboBox QAbstractItemView::item:selected {
    background-color: #0EA5E9;
    color: #FFFFFF;
}

QProgressBar {
    background-color: #E2E8F0;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 7px;
    height: 16px;
    text-align: center;
    font-size: 10px;
    font-weight: 700;
}

QProgressBar::chunk {
    background-color: #0EA5E9;
    border-radius: 6px;
}
"""


def get_theme_qss(theme: str) -> str:
    return LIGHT_THEME_QSS if theme == "light" else DARK_THEME_QSS