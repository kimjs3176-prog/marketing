"""문서의달인 화면 (PySide6).

토스·카카오톡 같은 국내 서비스의 화면 문법을 참고했다:
연회색 바탕 위의 흰 카드, 큰 글씨와 넉넉한 여백, 둥근 모서리, 파란 포인트색 하나,
프로필 사진이 있는 친구 목록 형태의 직원 목록.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QStyledItemDelegate, QTableWidget, QTableWidgetItem)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
                               QScrollArea, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

from . import __version__
from .analyzer import ALIGN_KO, line_label
from .drafter import DEFAULT_MODEL, LENGTHS
from .report import blocks_html
from .editmodel import EDITABLE_KINDS, KIND_LABELS, LABEL_KIND, Row, block_to_row, row_to_block, section_range
from .facts import missing_facts
from .keystore import get_api_key, migrate, set_api_key, store_name
from .lint import apply_fixes, lint_blocks
from .service import make_blocks, measure_pages, pick_base, render, verify
from .store import APP_NAME, PACK_EXT, Library, resource_path

MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]

# ---------------------------------------------------------------- 색·글꼴
BG, CARD, TEXT, SUB, FAINT, LINE = "#F2F4F6", "#FFFFFF", "#191F28", "#6B7684", "#8B95A1", "#E5E8EB"
BLUE, BLUE_DARK, BLUE_SOFT, RED, GREEN = "#3182F6", "#1B64DA", "#E8F3FF", "#F04452", "#03B26C"
AVATARS = ["#3182F6", "#03B26C", "#FF9F0A", "#A234C7", "#F04452", "#00A5B5", "#6B7684"]

QSS = f"""
* {{ font-family: 'Pretendard', '맑은 고딕', 'Malgun Gothic', 'Noto Sans CJK KR', sans-serif; font-size: 14px; color: {TEXT}; }}
QMainWindow, QWidget#root, QWidget#main, QScrollArea, QWidget#scrollBody {{ background: {BG}; }}
QScrollArea {{ border: none; }}
QWidget#sidebar {{ background: {CARD}; }}
QLabel {{ background: transparent; }}
QLabel#logo {{ font-size: 21px; font-weight: 700; }}
QLabel#caption {{ color: {FAINT}; font-size: 13px; font-weight: 500; }}
QLabel#h1 {{ font-size: 28px; font-weight: 700; }}
QLabel#h1sub {{ color: {SUB}; font-size: 15px; }}
QLabel#h2 {{ font-size: 18px; font-weight: 700; }}
QLabel#cardTitle {{ font-size: 16px; font-weight: 700; }}
QLabel#sub {{ color: {SUB}; font-size: 13px; }}
QLabel#faint {{ color: {FAINT}; font-size: 12px; }}
QLabel#statValue {{ font-size: 21px; font-weight: 700; }}
QLabel#good {{ color: {BLUE}; font-size: 12px; font-weight: 600; }}
QLabel#warn {{ color: #E8760C; font-size: 12px; font-weight: 600; }}
QLabel#rowTitle {{ font-size: 15px; font-weight: 600; }}
QLabel#field {{ color: {SUB}; font-size: 13px; font-weight: 600; }}
QLabel#chip {{ background: {BG}; border-radius: 15px; padding: 6px 12px; font-size: 13px; color: #333D4B; }}
QLabel#badge {{ background: {BG}; border-radius: 12px; font-size: 18px; font-weight: 700; }}
QLabel#toast {{ background: #333D4B; color: #FFFFFF; border-radius: 18px; padding: 11px 22px; font-size: 14px; font-weight: 500; }}

QFrame#card {{ background: {CARD}; border-radius: 20px; }}
QFrame#option {{ background: {CARD}; border: 2px solid {CARD}; border-radius: 18px; }}
QFrame#option[selected="true"] {{ background: {BLUE_SOFT}; border: 2px solid {BLUE}; }}
QFrame#line {{ background: {BG}; max-height: 1px; min-height: 1px; }}

QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border-radius: 14px; margin: 1px 0; }}
QListWidget::item:hover {{ background: #F9FAFB; }}
QListWidget::item:selected {{ background: {BG}; }}

QLineEdit, QPlainTextEdit, QComboBox {{ background: {BG}; border: 2px solid {BG}; border-radius: 12px; padding: 10px 12px; font-size: 15px; selection-background-color: {BLUE}; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border-color: {BLUE}; background: {CARD}; }}
QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled {{ color: {FAINT}; }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox QAbstractItemView {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 8px; selection-background-color: {BLUE_SOFT}; selection-color: {TEXT}; padding: 4px; }}

QPushButton {{ background: {BG}; border: none; border-radius: 12px; padding: 10px 16px; font-size: 14px; font-weight: 600; color: #4E5968; }}
QPushButton:hover {{ background: {LINE}; }}
QPushButton:disabled {{ color: #B0B8C1; }}
QPushButton::menu-indicator {{ image: none; width: 0; }}
QPushButton#primary {{ background: {BLUE}; color: #FFFFFF; font-size: 16px; font-weight: 700; border-radius: 14px; padding: 15px 20px; }}
QPushButton#primary:hover {{ background: {BLUE_DARK}; }}
QPushButton#primary:disabled {{ background: #C9E2FF; color: #FFFFFF; }}
QPushButton#soft {{ background: {BLUE_SOFT}; color: {BLUE_DARK}; }}
QPushButton#soft:hover {{ background: #D5E8FF; }}
QPushButton#soft:disabled {{ background: {BG}; color: #B0B8C1; }}
QPushButton#text {{ background: transparent; color: {SUB}; padding: 6px 8px; font-weight: 500; }}
QPushButton#text:hover {{ color: {TEXT}; background: transparent; }}
QPushButton#danger {{ background: transparent; color: {RED}; padding: 6px 8px; font-weight: 500; }}
QPushButton#white {{ background: {CARD}; }}
QPushButton#white:hover {{ background: {LINE}; }}
QPushButton#seg {{ background: transparent; color: {SUB}; border-radius: 16px; padding: 8px 18px; font-size: 15px; }}
QPushButton#seg:checked {{ background: {TEXT}; color: #FFFFFF; }}
QPushButton#seg:hover:!checked {{ background: {LINE}; }}

QCheckBox {{ color: #4E5968; spacing: 8px; }}
QTextBrowser {{ border: none; background: {CARD}; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px 1px; }}
QScrollBar::handle:vertical {{ background: #D9DEE3; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ height: 0; }}
QMenu {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 12px; padding: 6px; }}
QMenu::item {{ padding: 9px 18px; border-radius: 8px; }}
QMenu::item:selected {{ background: {BG}; }}
QDialog, QMessageBox, QInputDialog {{ background: {CARD}; }}
"""


def load_fonts() -> None:
    font_dir = resource_path("assets", "fonts")
    if font_dir.exists():
        for f in font_dir.glob("*.otf"):
            QFontDatabase.addApplicationFont(str(f))


def app_icon() -> QIcon:
    pm = QPixmap(128, 128)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(BLUE))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(8, 8, 112, 112, 30, 30)
    p.setPen(QColor("#FFFFFF"))
    f = QFont("Pretendard")
    f.setPixelSize(66)
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, "문")
    p.end()
    return QIcon(pm)


# ---------------------------------------------------------------- 작은 부품
def label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


def card(*, margins=(24, 22, 24, 22), spacing=12) -> tuple[QFrame, QVBoxLayout]:
    fr = QFrame()
    fr.setObjectName("card")
    lay = QVBoxLayout(fr)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return fr, lay


def hline() -> QFrame:
    ln = QFrame()
    ln.setObjectName("line")
    return ln


def clear_layout(lay: QLayout) -> None:
    while lay.count():
        item = lay.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def display_name(name: str) -> str:
    return re.sub(r"^\(샘플\)\s*", "", name)


def avatar(name: str, size: int = 44) -> QLabel:
    shown = display_name(name)
    color = AVATARS[sum(map(ord, shown)) % len(AVATARS)]
    lb = QLabel(shown[:1])
    lb.setFixedSize(size, size)
    lb.setAlignment(Qt.AlignCenter)
    lb.setStyleSheet(f"background:{color}; color:#FFFFFF; border-radius:{int(size * 0.38)}px;"
                     f"font-size:{int(size * 0.42)}px; font-weight:700;")
    return lb


class FlowLayout(QLayout):
    """칩처럼 가로로 흘러가다 줄바꿈하는 배치."""

    def __init__(self, spacing: int = 8):
        super().__init__()
        self._items = []
        self._gap = spacing

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _do(self, rect, test):
        x, y, row_h = rect.x(), rect.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            if x + hint.width() > rect.right() + 1 and row_h:
                x, y, row_h = rect.x(), y + row_h + self._gap, 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._gap
            row_h = max(row_h, hint.height())
        return y + row_h - rect.y()


class OptionCard(QFrame):
    """고르면 파란 테두리가 생기는 큰 선택 카드."""
    clicked = Signal()

    def __init__(self, title: str, desc: str):
        super().__init__()
        self.setObjectName("option")
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(4)
        lay.addWidget(label(title, "rowTitle"))
        lay.addWidget(label(desc, "sub", wrap=True))
        self._selected = False

    def isChecked(self) -> bool:
        return self._selected

    def setChecked(self, on: bool) -> None:
        self._selected = on
        self.setProperty("selected", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, e):
        self.clicked.emit()


class MultiLineDelegate(QStyledItemDelegate):
    """내용 칸: 여러 줄 편집 (표는 한 줄에 한 행, 칸은 ' | ' 로 나눔)."""

    def createEditor(self, parent, option, index):
        ed = QPlainTextEdit(parent)
        ed.setStyleSheet("QPlainTextEdit { border: 2px solid #3182F6; border-radius: 6px; padding: 4px; }")
        return ed

    def setEditorData(self, editor, index):
        editor.setPlainText(index.data() or "")

    def setModelData(self, editor, model, index):
        model.setData(index, editor.toPlainText())

    def updateEditorGeometry(self, editor, option, index):
        r = option.rect
        editor.setGeometry(r.x(), r.y(), r.width(), max(r.height(), 90))


class Worker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


class SettingsDialog(QDialog):
    def __init__(self, lib: Library, parent=None):
        super().__init__(parent)
        self.lib = lib
        self.setWindowTitle("설정")
        self.setMinimumWidth(520)
        cfg = lib.config()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 26, 28, 24)
        lay.setSpacing(8)
        lay.addWidget(label("설정", "h2"))
        lay.addSpacing(8)
        self.key = QLineEdit(get_api_key(lib) if store_name() != "설정 파일" or cfg.get("api_key") else "")
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText("sk-ant-…  (비워 두면 환경변수 ANTHROPIC_API_KEY 사용)")
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.addItems(MODELS)
        self.model.setCurrentText(cfg.get("model", DEFAULT_MODEL))
        self.dept = QLineEdit(cfg.get("dept", ""))
        self.dept.setPlaceholderText("예: 기술사업화실")
        self.examples = QCheckBox("문체를 더 정확히 따라 쓰도록 예시 문장도 함께 보내기")
        self.examples.setChecked(cfg.get("include_examples", True))
        for title, w in [("Claude API 키", self.key), ("AI 모델", self.model), ("기본 작성 부서", self.dept)]:
            lay.addWidget(label(title, "field"))
            lay.addWidget(w)
            if w is self.key:
                where = store_name()
                safe = where != "설정 파일"
                lay.addWidget(label(f"🔒 {where}에 안전하게 저장돼요" if safe else
                                    "⚠ 이 PC에 안전한 키 저장소가 없어 설정 파일에 저장돼요. 공용 PC라면 "
                                    "환경변수 ANTHROPIC_API_KEY 를 쓰세요.", "good" if safe else "warn", wrap=True))
            lay.addSpacing(6)
        lay.addWidget(self.examples)
        lay.addSpacing(6)
        lay.addWidget(label("직원 서식 보관함 위치", "field"))
        row = QHBoxLayout()
        self.lib_path = QLineEdit(str(lib.emp_dir))
        self.lib_path.setReadOnly(True)
        pick = QPushButton("바꾸기")
        pick.clicked.connect(self._pick_dir)
        reset = QPushButton("이 PC 기본값")
        reset.clicked.connect(lambda: self.lib_path.setText(str(lib.home / "employees")))
        row.addWidget(self.lib_path, 1)
        row.addWidget(pick)
        row.addWidget(reset)
        lay.addLayout(row)
        lay.addWidget(label("팀 공유 폴더(네트워크 드라이브)로 바꾸면 같은 폴더를 쓰는 동료와 대표 서식을 함께 써요. "
                            "API 키 같은 개인 설정은 이 PC에만 남아요.", "faint", wrap=True))
        note = label("초안을 쓸 때는 주제·요청사항과 서식 요약이 Claude API로 전송됩니다.", "faint", wrap=True)
        lay.addWidget(note)
        lay.addSpacing(10)
        row = QHBoxLayout()
        cancel = QPushButton("닫기")
        cancel.clicked.connect(self.reject)
        save = QPushButton("저장")
        save.setObjectName("primary")
        save.clicked.connect(self.accept)
        row.addWidget(cancel, 1)
        row.addWidget(save, 2)
        lay.addLayout(row)

    def _pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "직원 서식 보관함 폴더 선택", self.lib_path.text())
        if d:
            self.lib_path.setText(d)

    def accept(self):
        set_api_key(self.lib, self.key.text())
        self.lib.set_config(model=self.model.currentText().strip() or DEFAULT_MODEL,
                            dept=self.dept.text().strip(), include_examples=self.examples.isChecked())
        new_dir = Path(self.lib_path.text())
        if new_dir != self.lib.emp_dir:
            default = new_dir == self.lib.home / "employees"
            self.lib.set_library_dir(None if default else new_dir)
        super().accept()


# ---------------------------------------------------------------- 메인 창
class MainWindow(QMainWindow):
    def __init__(self, lib: Library | None = None):
        super().__init__()
        self.lib = lib or Library()
        self.worker: Worker | None = None
        self.last_saved: Path | None = None
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setWindowIcon(app_icon())
        self.resize(1240, 820)
        self.setMinimumSize(1040, 680)
        self.setAcceptDrops(True)

        root = QWidget()
        root.setObjectName("root")
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._build_sidebar())
        self.body = QStackedWidget()
        self.body.addWidget(self._build_welcome())
        self.body.addWidget(self._build_main())
        lay.addWidget(self.body, 1)
        self.setCentralWidget(root)

        self.toast_label = label("", "toast")
        self.toast_label.setParent(root)
        self.toast_label.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self.toast_label.hide)
        self.refresh_employees()
        if migrate(self.lib):
            QTimer.singleShot(400, lambda: self.toast(f"API 키를 {store_name()}로 옮겼어요"))

    # ------------------------------------------------------------ 왼쪽: 직원 목록
    def _build_sidebar(self):
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(292)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(16, 24, 16, 16)
        lay.setSpacing(10)
        top = QHBoxLayout()
        top.setContentsMargins(8, 0, 0, 0)
        top.addWidget(label(APP_NAME, "logo"))
        top.addStretch(1)
        gear = QPushButton("설정")
        gear.setObjectName("text")
        gear.clicked.connect(self.open_settings)
        top.addWidget(gear)
        lay.addLayout(top)
        lay.addSpacing(10)
        self.emp_count = label("직원", "caption")
        self.emp_count.setContentsMargins(8, 0, 0, 0)
        lay.addWidget(self.emp_count)
        self.emp_list = QListWidget()
        self.emp_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.emp_list.setFocusPolicy(Qt.NoFocus)
        self.emp_list.currentItemChanged.connect(lambda *_: self.on_employee_changed())
        lay.addWidget(self.emp_list, 1)
        add = QPushButton("직원 추가")
        add.setObjectName("soft")
        add.clicked.connect(self.add_employee)
        lay.addWidget(add)
        bulk = QPushButton("여러 직원 문서 한꺼번에 넣기")
        bulk.setObjectName("text")
        bulk.clicked.connect(lambda: self.add_bulk())
        lay.addWidget(bulk)
        imp = QPushButton("공유받은 대표 서식 가져오기")
        imp.setObjectName("text")
        imp.clicked.connect(lambda: self.import_packs())
        lay.addWidget(imp)
        return side

    def export_pack(self):
        name = self.current_employee()
        if not name or not self.lib.documents(name):
            self.toast("내보낼 문서가 없어요")
            return
        default = Path(self.lib.config().get("save_dir") or Path.home()) / f"{display_name(name)}_대표서식{PACK_EXT}"
        path, _ = QFileDialog.getSaveFileName(self, "대표 서식 내보내기", str(default), f"대표 서식 꾸러미 (*{PACK_EXT})")
        if path:
            out = self.lib.export_pack(name, path)
            self.toast(f"{out.name} 로 내보냈어요 — 동료에게 보내 주세요")

    def import_packs(self, files=None):
        if not files:
            files, _ = QFileDialog.getOpenFileNames(self, "대표 서식 가져오기", "", f"대표 서식 꾸러미 (*{PACK_EXT})")
        last, errs = None, []
        for f in files or []:
            try:
                last, e = self.lib.import_pack(f)
                errs += e
            except ValueError as e:
                errs.append(f"{Path(f).name}: {e}")
        if last:
            self.refresh_employees(last)
            self.toast(f"'{display_name(last)}' 대표 서식을 가져왔어요")
        if errs:
            QMessageBox.warning(self, "일부를 가져오지 못했어요", "\n".join(errs))

    def _employee_row(self, name: str, sub: str) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(10, 9, 10, 9)
        lay.setSpacing(12)
        lay.addWidget(avatar(name))
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label(display_name(name), "rowTitle"))
        col.addWidget(label(sub, "sub"))
        lay.addLayout(col, 1)
        return w

    # ------------------------------------------------------------ 처음 화면
    def _build_welcome(self):
        w = QWidget()
        w.setObjectName("main")
        outer = QVBoxLayout(w)
        outer.addStretch(2)
        box, lay = card(margins=(44, 40, 44, 36), spacing=10)
        box.setFixedWidth(540)
        lay.addWidget(label("잘 쓴 문서의 서식,\n이제 모두가 쓸 수 있어요", "h1"))
        lay.addSpacing(6)
        lay.addWidget(label("문서 잘 쓰는 직원의 한글 문서(HWP·HWPX)를 넣으면 대표 서식을 찾아 드려요. "
                            "그 서식으로 템플릿을 받거나, 주제만 주고 초안을 받아 보세요.", "h1sub", wrap=True))
        lay.addSpacing(18)
        for n, t in enumerate(["직원을 추가하고 그 직원이 쓴 문서를 넣어요", "대표 서식을 확인해요",
                               "템플릿이나 초안을 한글 문서로 받아요"], 1):
            row = QHBoxLayout()
            row.setSpacing(12)
            num = QLabel(str(n))
            num.setFixedSize(32, 32)
            num.setAlignment(Qt.AlignCenter)
            num.setStyleSheet(f"background:{BLUE_SOFT}; color:{BLUE}; border-radius:10px; font-size:15px; font-weight:700;")
            row.addWidget(num)
            row.addWidget(label(t, "rowTitle"), 1)
            lay.addLayout(row)
        lay.addSpacing(20)
        go = QPushButton("샘플로 먼저 체험하기")
        go.setObjectName("primary")
        go.clicked.connect(self.load_samples)
        lay.addWidget(go)
        add = QPushButton("직원 추가하고 시작하기")
        add.clicked.connect(self.add_employee)
        lay.addWidget(add)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(box)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(3)
        return w

    # ------------------------------------------------------------ 오른쪽: 본문
    def _build_main(self):
        w = QWidget()
        w.setObjectName("main")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(36, 30, 28, 0)
        lay.setSpacing(0)

        head = QHBoxLayout()
        head.setSpacing(16)
        self.head_avatar_box = QHBoxLayout()
        head.addLayout(self.head_avatar_box)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.head_name = label("", "h1")
        self.head_sub = label("", "h1sub")
        col.addWidget(self.head_name)
        col.addWidget(self.head_sub)
        head.addLayout(col, 1)
        more = QPushButton("관리")
        more.setObjectName("white")
        menu = QMenu(more)
        menu.addAction("이름 바꾸기", self.rename_employee)
        menu.addAction("대표 서식 내보내기 (.dmpack)…", self.export_pack)
        menu.addAction("이 직원 삭제", self.remove_employee)
        more.setMenu(menu)
        head.addWidget(more, 0, Qt.AlignTop)
        head.addSpacing(8)
        lay.addLayout(head)
        lay.addSpacing(22)

        seg = QHBoxLayout()
        seg.setSpacing(6)
        self.seg_group = QButtonGroup(self)
        self.pages = QStackedWidget()
        for i, (title, page) in enumerate([("대표 서식", self._build_profile_page()),
                                            ("문서 만들기", self._build_make_page()),
                                            ("등록한 문서", self._build_docs_page())]):
            b = QPushButton(title)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self.set_page(i))
            self.seg_group.addButton(b, i)
            seg.addWidget(b)
            self.pages.addWidget(page)
        seg.addStretch(1)
        lay.addLayout(seg)
        lay.addSpacing(16)
        lay.addWidget(self.pages, 1)
        self.seg_group.button(0).setChecked(True)
        return w

    def set_page(self, i: int) -> None:
        self.seg_group.button(i).setChecked(True)
        self.pages.setCurrentIndex(i)

    def _scroll(self) -> tuple[QScrollArea, QVBoxLayout]:
        area = QScrollArea()
        area.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("scrollBody")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 8, 28)
        lay.setSpacing(14)
        area.setWidget(body)
        return area, lay

    # -- 대표 서식
    def _build_profile_page(self):
        area, self.profile_lay = self._scroll()
        return area

    def _stat(self, title: str, value: str, foot: str = "", ok: bool = True) -> QFrame:
        fr, lay = card(margins=(20, 18, 20, 18), spacing=4)
        lay.addWidget(label(title, "sub"))
        v = label(value, "statValue")
        v.setWordWrap(True)
        lay.addWidget(v)
        if foot:
            lay.addWidget(label(foot, "good" if ok else "warn"))
        lay.addStretch(1)
        return fr

    def _kv(self, lay: QVBoxLayout, key: str, value: str) -> None:
        row = QHBoxLayout()
        k = label(key, "sub")
        k.setFixedWidth(84)
        row.addWidget(k, 0, Qt.AlignTop)
        v = label(value, "", wrap=True)
        v.setTextFormat(Qt.RichText)
        row.addWidget(v, 1)
        lay.addLayout(row)

    def _fill_profile(self, prof) -> None:
        lay = self.profile_lay
        clear_layout(lay)
        s = prof.summary
        n = s["doc_count"]
        body, page, ts, w = s["body"], s["page"] or {}, s["title_style"], s["writing"]

        def agree(k):
            c = body["agree"][k]
            return (f"문서 {n}건 모두 같아요" if c == n else f"{n}건 중 {c}건이 같아요"), c == n

        hero, hl = card()
        hl.addWidget(label("가장 전형적인 문서", "sub"))
        hl.addWidget(label(prof.representative.title, "h2", wrap=True))
        hl.addWidget(label(f"{display_name(prof.name)}님의 문서 {n}건 가운데 서식이 가장 대표적인 문서예요. "
                           "템플릿과 초안은 이 문서의 서식을 그대로 가져와요.", "sub", wrap=True))
        lay.addWidget(hero)

        grid = QGridLayout()
        grid.setSpacing(14)
        style = "개조식" if w["gaejosik_ratio"] >= 0.7 else ("서술식" if w["gaejosik_ratio"] <= 0.3 else "개조식 + 서술식")
        stats = [("본문 글꼴", body["font"] or "-", *agree("font")),
                 ("글자 크기", f'{body["size"]:g}pt', *agree("size")),
                 ("줄 간격", line_label(body["line"], body.get("line_type")), *agree("line")),
                 ("문체", style, f'문단 평균 {w["avg_len"]}자', True)]
        for i, (t, v, foot, ok) in enumerate(stats):
            grid.addWidget(self._stat(t, v, foot, ok), 0, i)
            grid.setColumnStretch(i, 1)
        lay.addLayout(grid)

        lv_card, ll = card()
        head = QHBoxLayout()
        head.addWidget(label("문단 수준 체계", "cardTitle"))
        head.addStretch(1)
        same = s["level_agree"] == n
        head.addWidget(label("모든 문서가 같은 체계예요" if same else f"{n}건 중 {s['level_agree']}건이 같은 체계예요",
                             "good" if same else "warn"))
        ll.addLayout(head)
        if not s["levels"]:
            ll.addWidget(label("머리 기호 없이 일반 문단으로 쓰는 편이에요.", "sub"))
        for i, lv in enumerate(s["levels"], 1):
            if i > 1:
                ll.addWidget(hline())
            row = QHBoxLayout()
            row.setSpacing(14)
            badge = label(lv["label"], "badge")
            badge.setFixedSize(46, 46)
            badge.setAlignment(Qt.AlignCenter)
            row.addWidget(badge)
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(label(f'{i}수준 · {lv["font"] or ""} {lv["size"]:g}pt{" 굵게" if lv["bold"] else ""}', "rowTitle"))
            ex = lv["examples"][0] if lv["examples"] else ""
            col.addWidget(label(f'{lv["label"]} {ex}' if ex else "", "sub", wrap=True))
            row.addLayout(col, 1)
            row.addWidget(label(f'들여쓰기 {lv["indent_pt"]:g}pt', "faint"), 0, Qt.AlignVCenter)
            ll.addLayout(row)
        lay.addWidget(lv_card)

        d_card, dl = card()
        dl.addWidget(label("서식 상세", "cardTitle"))
        m = page.get("margins", {})
        self._kv(dl, "용지", f'{page.get("paper", "-")} {"가로" if page.get("landscape") else "세로"}')
        self._kv(dl, "여백", f'위 {m.get("top", "-")} · 아래 {m.get("bottom", "-")} · 왼쪽 {m.get("left", "-")} · '
                           f'오른쪽 {m.get("right", "-")} mm')
        if ts:
            self._kv(dl, "제목", f'{ts["font"]} {ts["size"]:g}pt{" 굵게" if ts["bold"] else ""} · '
                               f'{ALIGN_KO.get(ts["align"], "")} 정렬{" · 상자(표) 안" if ts["in_table"] else ""}')
        self._kv(dl, "본문 정렬", ALIGN_KO.get(body["align"], body["align"]))
        newpage = s.get("l1_newpage", 0)
        self._kv(dl, "쪽 나눔", "대제목마다 새 쪽에서 시작" if newpage >= 0.5 else
                 ("일부 대제목만 새 쪽" if newpage > 0 else "쪽 나눔 없이 이어 씀"))
        self._kv(dl, "그림", f'문서당 {s.get("figures", {}).get("per_doc", 0):g}개')
        fill = s["tables"]["head_fill"]
        tbl = f'문서당 {s["tables"]["per_doc"]:g}개'
        if fill:
            tbl += (f' · 머리행 <span style="background:{fill}">&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;</span> '
                    f'<span style="color:{FAINT}">{fill}</span>')
        self._kv(dl, "표", tbl)
        lay.addWidget(d_card)

        for title, items in [("자주 쓰는 대제목", [h for h, _ in s["headings"]]),
                             ("문장 끝맺음", [f"{k}  {v}회" for k, v in w["endings"].items()])]:
            if not items:
                continue
            c, cl = card()
            cl.addWidget(label(title, "cardTitle"))
            flow = FlowLayout()
            for t in items:
                flow.addWidget(label(t, "chip"))
            holder = QWidget()
            holder.setLayout(flow)
            cl.addWidget(holder)
            lay.addWidget(c)
        lay.addStretch(1)

    # -- 등록한 문서
    def _build_docs_page(self):
        area, lay = self._scroll()
        box, self.docs_lay = card(spacing=4)
        lay.addWidget(box)
        hint = label("한글 문서(.hwpx, .hwp)를 창에 끌어다 놓아도 돼요. HWP는 자동으로 HWPX로 바꿔 보관해요.",
                     "faint", wrap=True)
        hint.setContentsMargins(8, 0, 8, 0)
        lay.addWidget(hint)
        lay.addStretch(1)
        return area

    def _fill_docs(self, name: str, prof) -> None:
        lay = self.docs_lay
        clear_layout(lay)
        head = QHBoxLayout()
        docs = self.lib.documents(name)
        head.addWidget(label(f"등록한 문서 {len(docs)}건", "cardTitle"))
        head.addStretch(1)
        add = QPushButton("문서 추가")
        add.setObjectName("soft")
        add.clicked.connect(self.add_documents)
        head.addWidget(add)
        lay.addLayout(head)
        lay.addSpacing(8)
        if not docs:
            lay.addWidget(label("아직 문서가 없어요. 이 직원이 쓴 문서를 3건 이상 넣으면 더 정확해요.", "sub", wrap=True))
        rep = prof.summary["representative"] if prof else None
        for i, d in enumerate(docs):
            if i:
                lay.addWidget(hline())
            row = QHBoxLayout()
            row.setSpacing(14)
            row.setContentsMargins(0, 8, 0, 8)
            ic = QLabel("한글")
            ic.setFixedSize(46, 46)
            ic.setAlignment(Qt.AlignCenter)
            ic.setStyleSheet(f"background:{BLUE_SOFT}; color:{BLUE}; border-radius:12px; font-size:13px; font-weight:700;")
            row.addWidget(ic)
            col = QVBoxLayout()
            col.setSpacing(2)
            try:
                title = self.lib.doc_profile(d).title
            except Exception:  # noqa: BLE001
                title = d.stem
            col.addWidget(label(title, "rowTitle"))
            col.addWidget(label(d.name, "sub"))
            row.addLayout(col, 1)
            if d.name == rep:
                row.addWidget(label("가장 전형적", "good"))
            rm = QPushButton("빼기")
            rm.setObjectName("danger")
            rm.clicked.connect(lambda _=False, f=d.name: self.remove_document(f))
            row.addWidget(rm)
            lay.addLayout(row)

    # -- 문서 만들기
    def _build_make_page(self):
        w = QWidget()
        w.setObjectName("main")
        outer = QHBoxLayout(w)
        outer.setContentsMargins(0, 0, 8, 24)
        outer.setSpacing(16)

        area, fl = self._scroll()
        fl.setContentsMargins(0, 0, 8, 0)
        fl.addWidget(label("어떤 문서를 만들까요?", "h2"))
        self.mode_template = OptionCard("기본 템플릿", "대표 서식 그대로, 내용은 비워 둔 양식을 받아요")
        self.mode_draft = OptionCard("주제로 초안 작성", "주제만 주면 이 직원의 문체로 AI가 초안을 써요")
        self.mode_template.clicked.connect(lambda: self._set_mode(False))
        self.mode_draft.clicked.connect(lambda: self._set_mode(True))
        fl.addWidget(self.mode_template)
        fl.addWidget(self.mode_draft)

        form, fo = card(spacing=6)
        self.topic = QLineEdit()
        self.topic.setPlaceholderText("예: 2027년 기술이전 활성화 추진계획")
        self.dept = QLineEdit(self.lib.config().get("dept", ""))
        self.dept.setPlaceholderText("예: 기술사업화실")
        self.length = QComboBox()
        self.length.addItems(list(LENGTHS))
        self.length.setCurrentText("1쪽")
        self.request = QPlainTextEdit()
        self.request.setFixedHeight(104)
        self.request.setPlaceholderText("꼭 들어갈 내용·수치·참고 자료를 붙여 넣어 주세요\n"
                                        "예) 목표 450건, 기술료 40억 원 / 지역 순회 설명회 신설")
        self.base_doc = QComboBox()
        self.base_doc.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.base_doc.setMinimumContentsLength(10)
        self.keep_headings = QCheckBox("대표 문서의 대제목(예: 추진 배경)을 그대로 둘게요")
        self.keep_headings.setChecked(True)
        self.topic_label = label("문서 제목", "field")
        self.draft_only = []
        fo.addWidget(self.topic_label)
        fo.addWidget(self.topic)
        row = QHBoxLayout()
        row.setSpacing(12)
        for title, wd, stretch in [("작성 부서", self.dept, 3), ("분량", self.length, 2)]:
            col = QVBoxLayout()
            col.setSpacing(6)
            lb = label(title, "field")
            col.addWidget(lb)
            col.addWidget(wd)
            row.addLayout(col, stretch)
            self.draft_only += [lb, wd]
        fo.addSpacing(8)
        fo.addLayout(row)
        fo.addSpacing(8)
        lb = label("요청사항 · 자료", "field")
        fo.addWidget(lb)
        fo.addWidget(self.request)
        self.draft_only += [lb, self.request]
        fo.addSpacing(8)
        fo.addWidget(label("서식을 가져올 문서", "field"))
        fo.addWidget(self.base_doc)
        fo.addSpacing(4)
        fo.addWidget(self.keep_headings)
        fl.addWidget(form)
        fl.addStretch(1)
        left = QWidget()
        left.setObjectName("main")
        left.setMinimumWidth(420)
        fl_outer = QVBoxLayout(left)
        fl_outer.setContentsMargins(0, 0, 0, 0)
        fl_outer.setSpacing(12)
        fl_outer.addWidget(area, 1)
        fl = fl_outer

        self.make_btn = QPushButton("템플릿 만들기")
        self.make_btn.setObjectName("primary")
        self.make_btn.setCursor(Qt.PointingHandCursor)
        self.make_btn.clicked.connect(self.make_document)
        fl.addWidget(self.make_btn)

        self.result_card, rl = card(margins=(20, 16, 20, 16), spacing=10)
        self.result_label = label("", "rowTitle", wrap=True)
        self.result_path = label("", "sub", wrap=True)
        rl.addWidget(self.result_label)
        rl.addWidget(self.result_path)
        row = QHBoxLayout()
        self.open_btn = QPushButton("한글로 열기")
        self.open_btn.setObjectName("soft")
        self.open_btn.clicked.connect(lambda: self.last_saved and QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self.last_saved))))
        self.folder_btn = QPushButton("폴더 열기")
        self.folder_btn.clicked.connect(lambda: self.last_saved and QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self.last_saved.parent))))
        row.addWidget(self.open_btn)
        row.addWidget(self.folder_btn)
        rl.addLayout(row)
        self.result_card.hide()
        fl.addWidget(self.result_card)

        prev, pl = card(margins=(8, 20, 8, 8), spacing=8)
        t = label("미리보기", "cardTitle")
        t.setContentsMargins(16, 0, 16, 0)
        pl.addWidget(t)
        s = label("내용 구성만 보여 드려요. 글꼴과 간격은 한글에서 대표 서식 그대로 적용돼요.", "faint", wrap=True)
        s.setContentsMargins(16, 0, 16, 0)
        pl.addWidget(s)
        self.preview = QTextBrowser()
        self.preview.document().setDocumentMargin(16)
        pl.addWidget(self.preview, 1)

        self.make_stack = QStackedWidget()
        self.make_stack.addWidget(left)
        self.make_stack.addWidget(self._build_editor())
        outer.addWidget(self.make_stack, 5)
        outer.addWidget(prev, 6)
        self._set_mode(False)
        return w

    # ------------------------------------------------------------ 검토·수정 화면
    def _build_editor(self):
        w = QWidget()
        w.setObjectName("main")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.ed_title = label("초안을 확인하고 고쳐 주세요", "h2")
        lay.addWidget(self.ed_title)
        self.ed_info = label("", "sub", wrap=True)
        lay.addWidget(self.ed_info)

        box, bl = card(margins=(12, 12, 12, 12), spacing=8)
        self.ed_table = QTableWidget(0, 4)
        self.ed_table.setHorizontalHeaderLabels(["종류", "수준", "내용", "새 쪽"])
        hh = self.ed_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.ed_table.verticalHeader().setVisible(False)
        self.ed_table.setWordWrap(True)
        self.ed_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.ed_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.ed_table.setItemDelegateForColumn(2, MultiLineDelegate(self.ed_table))
        self.ed_table.setStyleSheet(f"QTableWidget {{ border: none; gridline-color: {LINE}; }}"
                                    f"QHeaderView::section {{ background: {BG}; border: none; padding: 6px; "
                                    f"font-weight: 600; color: {SUB}; }}")
        self.ed_table.itemChanged.connect(lambda *_: self._schedule_refresh())
        bl.addWidget(self.ed_table, 1)
        row = QHBoxLayout()
        for text, slot in [("위로", lambda: self._move_row(-1)), ("아래로", lambda: self._move_row(1)),
                           ("본문 추가", self._add_row), ("삭제", self._del_row)]:
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        bl.addLayout(row)
        lay.addWidget(box, 1)

        lint_box, ll = card(margins=(16, 12, 16, 12), spacing=6)
        head = QHBoxLayout()
        self.lint_title = label("표기 점검", "cardTitle")
        head.addWidget(self.lint_title)
        head.addStretch(1)
        self.lint_fix_btn = QPushButton("표기 자동 고치기")
        self.lint_fix_btn.setObjectName("soft")
        self.lint_fix_btn.clicked.connect(self._fix_lint)
        head.addWidget(self.lint_fix_btn)
        ll.addLayout(head)
        self.lint_list = QListWidget()
        self.lint_list.setMaximumHeight(110)
        self.lint_list.setStyleSheet("QListWidget::item { padding: 4px 6px; }")
        self.lint_list.itemClicked.connect(lambda it: self.ed_table.selectRow(it.data(Qt.UserRole)))
        ll.addWidget(self.lint_list)
        lay.addWidget(lint_box)

        ai_row = QHBoxLayout()
        self.ai_instr = QLineEdit()
        self.ai_instr.setPlaceholderText("선택한 장을 어떻게 고칠까요? 예: 더 짧게, 수치 중심으로")
        self.ai_btn = QPushButton("선택한 장 AI로 다시 쓰기")
        self.ai_btn.setObjectName("soft")
        self.ai_btn.clicked.connect(self._rewrite_section)
        ai_row.addWidget(self.ai_instr, 1)
        ai_row.addWidget(self.ai_btn)
        lay.addLayout(ai_row)

        bottom = QHBoxLayout()
        back = QPushButton("← 처음으로")
        back.clicked.connect(lambda: self.make_stack.setCurrentIndex(0))
        self.save_btn = QPushButton("한글 문서로 저장")
        self.save_btn.setObjectName("primary")
        self.save_btn.clicked.connect(self._save_edited)
        bottom.addWidget(back)
        bottom.addWidget(self.save_btn, 1)
        lay.addLayout(bottom)

        self.ed_saved = label("", "sub", wrap=True)
        self.ed_saved.hide()
        lay.addWidget(self.ed_saved)
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.timeout.connect(self._refresh_editor)
        self.edit_ctx: dict = {}
        return w

    def _open_editor(self, prof, topic, blocks, missing, pages, base, kind, can_ai):
        self.edit_ctx = dict(prof=prof, topic=topic, base=base, kind=kind)
        self.ed_title.setText(f"{kind}을 확인하고 고쳐 주세요")
        info = f"예상 분량 약 {pages:.1f}쪽 · 고친 내용은 오른쪽 미리보기에 바로 반영돼요."
        if missing:
            info += "\n⚠ 요청 자료 중 초안에 없는 내용: " + ", ".join(missing)
        self.ed_info.setText(info)
        self.ai_btn.setEnabled(can_ai)
        self.ai_instr.setEnabled(can_ai)
        if not can_ai:
            self.ai_instr.setPlaceholderText("AI로 다시 쓰기는 설정에 Claude API 키가 있을 때 쓸 수 있어요")
        self.ed_saved.hide()
        self._load_rows([block_to_row(b) for b in blocks])
        self.make_stack.setCurrentIndex(1)

    def _load_rows(self, rows: list[Row], select: int | None = None):
        t = self.ed_table
        t.blockSignals(True)
        t.setRowCount(0)
        self._rows_meta: list[Row] = []
        for r in rows:
            self._append_row(r)
        t.blockSignals(False)
        t.resizeRowsToContents()
        if select is not None and 0 <= select < t.rowCount():
            t.selectRow(select)
        self._refresh_editor()

    def _append_row(self, r: Row, at: int | None = None):
        t = self.ed_table
        i = t.rowCount() if at is None else at
        t.insertRow(i)
        self._rows_meta.insert(i, r)
        if r.kind in EDITABLE_KINDS:
            kind = QComboBox()
            kind.addItems([KIND_LABELS[k] for k in EDITABLE_KINDS])
            kind.setCurrentText(KIND_LABELS[r.kind])
            kind.currentTextChanged.connect(lambda *_: self._schedule_refresh())
            t.setCellWidget(i, 0, kind)
        else:
            it = QTableWidgetItem(KIND_LABELS.get(r.kind, r.kind) + (f" · {r.block.name}" if r.block and r.block.name else ""))
            it.setFlags(Qt.ItemIsEnabled)
            t.setItem(i, 0, it)
        lvl = QComboBox()
        lvl.addItems(["1", "2", "3", "4"])
        lvl.setCurrentText(str(r.level))
        lvl.setEnabled(r.kind == "item")
        lvl.currentTextChanged.connect(lambda *_: self._schedule_refresh())
        t.setCellWidget(i, 1, lvl)
        text = QTableWidgetItem(r.text)
        if r.kind in ("org", "sign", "empty"):
            text.setFlags(Qt.ItemIsEnabled)
        t.setItem(i, 2, text)
        pb = QTableWidgetItem()
        pb.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
        pb.setCheckState(Qt.Checked if r.page_break else Qt.Unchecked)
        t.setItem(i, 3, pb)

    def _rows(self) -> list[Row]:
        t = self.ed_table
        out = []
        for i in range(t.rowCount()):
            meta = self._rows_meta[i]
            w = t.cellWidget(i, 0)
            kind = LABEL_KIND.get(w.currentText(), meta.kind) if isinstance(w, QComboBox) else meta.kind
            lvl = int(t.cellWidget(i, 1).currentText())
            t.cellWidget(i, 1).setEnabled(kind == "item")
            text = t.item(i, 2).text() if t.item(i, 2) else ""
            pb = t.item(i, 3).checkState() == Qt.Checked if t.item(i, 3) else False
            out.append(Row(kind, lvl, text, pb, meta.block))
        return out

    def _editor_blocks(self):
        return [row_to_block(r) for r in self._rows()]

    def _schedule_refresh(self):
        self._refresh_timer.start(250)

    def _refresh_editor(self):
        if not self.edit_ctx:
            return
        prof = self.edit_ctx["prof"]
        blocks = self._editor_blocks()
        self.preview.setHtml(blocks_html(blocks, prof))
        issues = lint_blocks(blocks, prof.summary["writing"]["gaejosik_ratio"])
        self._issues = issues
        self.lint_list.clear()
        for iss in issues:
            fix = f" → {iss.fix.strip()}" if iss.fix and iss.found else ""
            found = f" '{iss.found}'" if iss.found else ""
            it = QListWidgetItem(f"{iss.block + 1}행 · {iss.rule}{found}{fix} — {iss.message}")
            it.setData(Qt.UserRole, iss.block)
            it.setToolTip(it.text())
            self.lint_list.addItem(it)
        fixable = sum(1 for i in issues if i.fix)
        self.lint_title.setText(f"표기 점검 {len(issues)}건" if issues else "표기 점검 — 문제 없어요")
        self.lint_fix_btn.setEnabled(fixable > 0)
        self.lint_fix_btn.setText(f"표기 자동 고치기 ({fixable})" if fixable else "표기 자동 고치기")

    def _fix_lint(self):
        blocks = self._editor_blocks()
        fixed, n = apply_fixes(blocks, [i for i in getattr(self, "_issues", []) if i.fix])
        metas = self._rows_meta
        rows = [block_to_row(b) for b in fixed]
        for r, m in zip(rows, metas):
            r.block = m.block if m.block and r.kind == m.kind else r.block
        self._load_rows(rows)
        self.toast(f"표기 {n}곳을 고쳤어요")

    def _move_row(self, d: int):
        i = self.ed_table.currentRow()
        rows = self._rows()
        j = i + d
        if i < 0 or not 0 <= j < len(rows):
            return
        rows[i], rows[j] = rows[j], rows[i]
        self._load_rows(rows, select=j)

    def _add_row(self):
        i = self.ed_table.currentRow()
        rows = self._rows()
        at = (i + 1) if i >= 0 else len(rows)
        rows.insert(at, Row("body", 1, "[새 문단]"))
        self._load_rows(rows, select=at)

    def _del_row(self):
        i = self.ed_table.currentRow()
        rows = self._rows()
        if 0 <= i < len(rows):
            del rows[i]
            self._load_rows(rows, select=min(i, len(rows) - 1))

    def _rewrite_section(self):
        from .drafter import rewrite_part
        i = self.ed_table.currentRow()
        if i < 0:
            self.toast("다시 쓸 장의 문단을 하나 골라 주세요")
            return
        blocks = self._editor_blocks()
        start, end = section_range(blocks, i)
        cfg = self.lib.config()
        api_key = get_api_key(self.lib)
        prof, instr = self.edit_ctx["prof"], self.ai_instr.text()

        def job():
            return start, end, rewrite_part(prof, blocks, start, end, instr, api_key=api_key,
                                            model=cfg.get("model", DEFAULT_MODEL),
                                            include_examples=cfg.get("include_examples", True))

        self.ai_btn.setEnabled(False)
        self.ai_btn.setText("다시 쓰는 중…")
        self.worker = Worker(job)
        self.worker.done.connect(self._rewritten)
        self.worker.failed.connect(self._rewrite_failed)
        self.worker.start()

    def _rewritten(self, res):
        start, end, new = res
        rows = self._rows()
        rows[start:end] = [block_to_row(b) for b in new]
        self.ai_btn.setEnabled(True)
        self.ai_btn.setText("선택한 장 AI로 다시 쓰기")
        self._load_rows(rows, select=start)
        self.toast(f"{end - start}개 문단을 {len(new)}개로 다시 썼어요")

    def _rewrite_failed(self, msg):
        self.ai_btn.setEnabled(True)
        self.ai_btn.setText("선택한 장 AI로 다시 쓰기")
        QMessageBox.warning(self, "다시 쓰지 못했어요", msg)

    def _save_edited(self):
        ctx = self.edit_ctx
        prof, base, kind, topic = ctx["prof"], ctx["base"], ctx["kind"], ctx["topic"]
        blocks = self._editor_blocks()
        base = base or pick_base(prof, blocks)
        data = render(prof, blocks, base)
        issues = verify(data)
        if issues:
            QMessageBox.warning(self, "확인이 필요해요", "만든 문서에서 문제가 발견됐어요. '서식을 가져올 문서'를 바꿔 보세요.\n\n"
                                + "\n".join(issues[:10]))
        pages = measure_pages(prof, blocks, data, base)
        stem = re.sub(r'[\\/:*?"<>|]+', "_", topic) if topic else f"{display_name(prof.name)}_{kind}"
        default_dir = Path(self.lib.config().get("save_dir") or (Path.home() / "Documents"))
        if not default_dir.exists():
            default_dir = Path.home()
        path, _ = QFileDialog.getSaveFileName(self, f"{kind} 저장", str(default_dir / f"{stem}.hwpx"),
                                              "한글 문서 (*.hwpx)")
        if not path:
            self.toast("저장하지 않았어요")
            return
        if not path.lower().endswith(".hwpx"):
            path += ".hwpx"
        Path(path).write_bytes(data)
        self.lib.set_config(save_dir=str(Path(path).parent))
        self.last_saved = Path(path)
        self.ed_saved.setText(f"저장했어요 · 예상 분량 약 {pages:.1f}쪽\n{path}")
        self.ed_saved.show()
        self.result_label.setText(f"{kind}을 저장했어요 · 예상 분량 약 {pages:.1f}쪽")
        self.result_path.setText(path)
        self.result_card.show()
        self.toast(f"{kind}을 저장했어요 — 한글에서 열어 보세요")
        QDesktopServices.openUrl(QUrl.fromLocalFile(path)) if self.lib.config().get("open_after_save") else None

    def _set_mode(self, draft: bool) -> None:
        self.mode_template.setChecked(not draft)
        self.mode_draft.setChecked(draft)
        for wd in self.draft_only:
            wd.setVisible(draft)
        self.keep_headings.setVisible(not draft)
        self.topic_label.setText("주제" if draft else "문서 제목 (비워 둬도 돼요)")
        self.make_btn.setText("초안 작성하기" if draft else "템플릿 만들기")

    # ------------------------------------------------------------ 알림
    def toast(self, text: str, ms: int = 2600) -> None:
        self.toast_label.setText(text)
        self.toast_label.adjustSize()
        parent = self.centralWidget()
        self.toast_label.move((parent.width() - self.toast_label.width()) // 2 + 146,
                              22)
        self.toast_label.show()
        self.toast_label.raise_()
        self._toast_timer.start(ms)

    # ------------------------------------------------------------ 직원·문서
    def current_employee(self) -> str | None:
        it = self.emp_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def refresh_employees(self, select: str | None = None):
        select = select or self.current_employee()
        self.emp_list.blockSignals(True)
        self.emp_list.clear()
        names = self.lib.employees()
        self.emp_count.setText(f"직원 {len(names)}명" if names else "직원")
        for name in names:
            n = len(self.lib.documents(name))
            it = QListWidgetItem()
            it.setData(Qt.UserRole, name)
            row = self._employee_row(name, f"문서 {n}건" if n else "문서를 넣어 주세요")
            it.setSizeHint(QSize(0, 64))
            self.emp_list.addItem(it)
            self.emp_list.setItemWidget(it, row)
            if name == select:
                self.emp_list.setCurrentItem(it)
        if self.emp_list.currentItem() is None and self.emp_list.count():
            self.emp_list.setCurrentRow(0)
        self.emp_list.blockSignals(False)
        self.on_employee_changed()

    def on_employee_changed(self):
        name = self.current_employee()
        if not name:
            self.body.setCurrentIndex(0)
            return
        self.body.setCurrentIndex(1)
        clear_layout(self.head_avatar_box)
        self.head_avatar_box.addWidget(avatar(name, 60))
        self.head_name.setText(display_name(name))
        self.base_doc.clear()
        self.preview.clear()
        self.result_card.hide()
        docs = self.lib.documents(name)
        prof = None
        if docs:
            try:
                prof = self.lib.profile(name)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, APP_NAME, f"분석 중 문제가 생겼어요.\n{e}")
        self._fill_docs(name, prof)
        if prof is None:
            self.head_sub.setText("문서를 넣으면 대표 서식을 찾아 드려요")
            clear_layout(self.profile_lay)
            box, bl = card(margins=(32, 32, 32, 32))
            bl.addWidget(label("아직 분석할 문서가 없어요", "h2"))
            bl.addWidget(label("이 직원이 쓴 한글 문서(.hwpx, .hwp)를 창에 끌어다 놓거나 아래 버튼으로 넣어 주세요.", "sub", wrap=True))
            b = QPushButton("문서 추가")
            b.setObjectName("primary")
            b.clicked.connect(self.add_documents)
            bl.addWidget(b)
            self.profile_lay.addWidget(box)
            self.profile_lay.addStretch(1)
            return
        s = prof.summary
        self.head_sub.setText(f"문서 {s['doc_count']}건 분석 · 서식 일관성 {s['consistency']}%")
        self._fill_profile(prof)
        self.base_doc.addItem(f"자동 · 가장 전형적인 문서 ({prof.representative.title})", None)
        for d in docs:
            self.base_doc.addItem(d.name, str(d))

    def add_employee(self):
        name, ok = QInputDialog.getText(self, "직원 추가", "누구의 서식을 모을까요?\n(예: 홍길동, 기획팀 홍길동)")
        if ok and name.strip():
            self.refresh_employees(self.lib.add_employee(name.strip()))
            self.set_page(2)

    def rename_employee(self):
        old = self.current_employee()
        if not old:
            return
        new, ok = QInputDialog.getText(self, "이름 바꾸기", "새 이름", text=old)
        if ok and new.strip() and new.strip() != old:
            self.refresh_employees(self.lib.rename_employee(old, new.strip()))

    def remove_employee(self):
        name = self.current_employee()
        if name and QMessageBox.question(self, "직원 삭제", f"'{display_name(name)}'님과 등록한 문서를 보관함에서 지울까요?\n"
                                         "원본 파일은 지워지지 않아요.") == QMessageBox.Yes:
            self.lib.remove_employee(name)
            self.refresh_employees()

    def _add_files(self, name: str, files):
        errors = self.lib.add_documents(name, files)
        self.refresh_employees(name)
        if errors:
            QMessageBox.warning(self, "넣지 못한 문서가 있어요", "\n".join(errors))
        else:
            self.toast(f"문서 {len(files)}건을 넣었어요")

    def add_documents(self):
        name = self.current_employee()
        if not name:
            self.add_employee()
            name = self.current_employee()
            if not name:
                return
        files, _ = QFileDialog.getOpenFileNames(self, f"{display_name(name)}님의 문서 선택", "", "한글 문서 (*.hwpx *.hwp)")
        if files:
            self._add_files(name, files)

    def add_bulk(self, files=None):
        if not files:
            files, _ = QFileDialog.getOpenFileNames(self, "여러 직원의 문서 선택", "", "한글 문서 (*.hwpx *.hwp)")
        if not files:
            return
        groups = self.lib.group_by_creator(files)
        summary = "\n".join(f"· {who}  {len(fs)}건" for who, fs in groups.items())
        if QMessageBox.question(self, "작성자별로 나눠 넣을게요",
                                f"문서 속성의 작성자 정보로 이렇게 나눠요.\n\n{summary}\n\n넣을까요?") != QMessageBox.Yes:
            return
        for who, fs in groups.items():
            self.lib.add_documents(who, fs)
        self.refresh_employees(next(iter(groups)))
        self.toast(f"직원 {len(groups)}명의 문서를 넣었어요")

    def remove_document(self, filename: str):
        name = self.current_employee()
        if name:
            self.lib.remove_document(name, filename)
            self.refresh_employees(name)

    def load_samples(self):
        names = self.lib.load_samples()
        self.refresh_employees(names[0] if names else None)
        self.toast(f"샘플 직원 {len(names)}명을 불러왔어요")

    def open_settings(self):
        if SettingsDialog(self.lib, self).exec():
            self.refresh_employees()
            if not self.dept.text():
                self.dept.setText(self.lib.config().get("dept", ""))
            self.toast("설정을 저장했어요")

    # ------------------------------------------------------------ 드래그 앤 드롭
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        packs = [u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith(PACK_EXT)]
        if packs:
            self.import_packs(packs)
            return
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith((".hwpx", ".hwp"))]
        if not files:
            self.toast("한글 문서(.hwpx, .hwp)만 넣을 수 있어요")
            return
        name = self.current_employee()
        if name:
            self._add_files(name, files)
        else:
            self.add_bulk(files)

    # ------------------------------------------------------------ 문서 만들기
    def make_document(self):
        name = self.current_employee()
        prof = self.lib.profile(name) if name else None
        if prof is None:
            self.toast("먼저 이 직원의 문서를 넣어 주세요")
            return
        draft = self.mode_draft.isChecked()
        topic = self.topic.text().strip()
        cfg = self.lib.config()
        api_key = get_api_key(self.lib)
        if draft and not topic:
            self.toast("어떤 주제로 쓸지 알려 주세요")
            self.topic.setFocus()
            return
        if draft and not api_key:
            if QMessageBox.question(self, "API 키가 필요해요",
                                    "AI 초안 작성에는 Claude API 키가 필요해요. 지금 설정할까요?\n\n"
                                    "'아니요'를 누르면 대표 서식 뼈대에 주제만 넣은 초안을 만들어요."
                                    ) == QMessageBox.Yes:
                self.open_settings()
                return
        base_path = self.base_doc.currentData()
        base = self.lib.doc_profile(Path(base_path)) if base_path else None
        mode = "template" if not draft else ("draft" if api_key else "outline")
        kwargs = dict(topic=topic, request=self.request.toPlainText(), length=self.length.currentText(),
                      dept=self.dept.text(), keep_headings=self.keep_headings.isChecked(), api_key=api_key,
                      model=cfg.get("model", DEFAULT_MODEL), include_examples=cfg.get("include_examples", True),
                      base=base)

        def job():
            blocks = make_blocks(prof, mode, **kwargs)
            data = render(prof, blocks, base)
            missing = missing_facts(kwargs["request"], blocks) if mode == "draft" else []
            pages = measure_pages(prof, blocks, data, base)
            return blocks, data, verify(data), missing, pages

        self.make_btn.setEnabled(False)
        self.make_btn.setText("초안을 쓰고 있어요… (30초~1분)" if mode == "draft" else "만들고 있어요…")
        self.result_card.hide()
        self.worker = Worker(job)
        self.worker.done.connect(lambda res: self._made(prof, topic, res))
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _reset_make_btn(self):
        self.make_btn.setEnabled(True)
        self.make_btn.setText("초안 작성하기" if self.mode_draft.isChecked() else "템플릿 만들기")

    def _made(self, prof, topic, res):
        blocks, data, issues, missing, pages = res
        self._reset_make_btn()
        if issues:
            QMessageBox.warning(self, "확인이 필요해요", "만든 문서에서 문제가 발견됐어요. '서식을 가져올 문서'를 바꿔 보세요.\n\n"
                                + "\n".join(issues[:10]))
        kind = "초안" if self.mode_draft.isChecked() else "템플릿"
        cfg = self.lib.config()
        can_ai = bool(get_api_key(self.lib))
        base_path = self.base_doc.currentData()
        base = self.lib.doc_profile(Path(base_path)) if base_path else None
        self._open_editor(prof, topic, blocks, missing, pages, base, kind, can_ai)

    def _failed(self, msg):
        self._reset_make_btn()
        QMessageBox.warning(self, "만들지 못했어요", msg)


def run(argv=None) -> int:
    app = QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    load_fonts()
    app.setStyleSheet(QSS)
    app.setWindowIcon(app_icon())
    win = MainWindow()
    win.show()
    return app.exec()
