"""문서의달인 화면 (PySide6)."""
from __future__ import annotations

import os
import re
import sys
from datetime import date
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QFont, QIcon, QPixmap, QPainter, QColor
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit,
                               QPushButton, QRadioButton, QSizePolicy, QSplitter, QTabWidget, QTextBrowser, QToolBar,
                               QVBoxLayout, QWidget)

from . import __version__
from .drafter import DEFAULT_MODEL, LENGTHS
from .report import blocks_html, profile_html
from .service import make_blocks, render, verify
from .store import APP_NAME, Library

MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]

QSS = """
* { font-family: '맑은 고딕', 'Malgun Gothic', 'Noto Sans CJK KR', 'Apple SD Gothic Neo', sans-serif; font-size: 10pt; }
QMainWindow, QWidget#page { background: #f6f8fb; }
QToolBar { background: #ffffff; border: none; border-bottom: 1px solid #e3e8ef; padding: 6px; spacing: 6px; }
QToolBar QToolButton { padding: 6px 10px; border-radius: 6px; color: #1e293b; }
QToolBar QToolButton:hover { background: #eef3f8; }
QLabel#brand { font-size: 15pt; font-weight: 700; color: #1f5f8b; padding: 0 12px 0 4px; }
QLabel#section { font-weight: 700; color: #334155; padding: 8px 2px 4px 2px; }
QLabel#hint { color: #64748b; }
QListWidget { background: #ffffff; border: 1px solid #e3e8ef; border-radius: 8px; padding: 4px; }
QListWidget::item { padding: 7px 8px; border-radius: 6px; }
QListWidget::item:selected { background: #e1edf7; color: #0f3d5e; }
QTabWidget::pane { border: 1px solid #e3e8ef; border-radius: 8px; background: #ffffff; top: -1px; }
QTabBar::tab { padding: 8px 18px; background: transparent; color: #475569; }
QTabBar::tab:selected { color: #1f5f8b; font-weight: 700; border-bottom: 2px solid #1f5f8b; }
QTextBrowser { border: none; background: #ffffff; }
QLineEdit, QPlainTextEdit, QComboBox { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 5px 7px; }
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border-color: #1f5f8b; }
QPushButton { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 12px; color: #1e293b; }
QPushButton:hover { background: #f1f5f9; }
QPushButton:disabled { color: #94a3b8; }
QPushButton#primary { background: #1f5f8b; border-color: #1f5f8b; color: #ffffff; font-weight: 700; padding: 9px 20px; }
QPushButton#primary:hover { background: #184d72; }
QPushButton#primary:disabled { background: #94a3b8; border-color: #94a3b8; }
QFrame#card { background: #ffffff; border: 1px solid #e3e8ef; border-radius: 8px; }
"""


def app_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#1f5f8b"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 12, 12)
    p.setPen(QColor("#ffffff"))
    f = QFont()
    f.setPixelSize(34)
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, "문")
    p.end()
    return QIcon(pm)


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
        self.setMinimumWidth(460)
        cfg = lib.config()
        form = QFormLayout()
        self.key = QLineEdit(cfg.get("api_key", ""))
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText("sk-ant-... (비워 두면 환경변수 ANTHROPIC_API_KEY 사용)")
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.addItems(MODELS)
        self.model.setCurrentText(cfg.get("model", DEFAULT_MODEL))
        self.dept = QLineEdit(cfg.get("dept", ""))
        self.dept.setPlaceholderText("예: 기술사업화실")
        self.examples = QCheckBox("초안 작성 시 분석 문서의 예시 문장을 함께 보내 문체를 더 정확히 따라 쓰기")
        self.examples.setChecked(cfg.get("include_examples", True))
        form.addRow("Claude API 키", self.key)
        form.addRow("모델", self.model)
        form.addRow("기본 작성 부서", self.dept)
        form.addRow("", self.examples)
        note = QLabel("API 키는 이 PC의 사용자 폴더에만 저장됩니다.\n"
                      f"보관 위치: {lib.home}\n"
                      "초안 작성 시 주제·요청사항과 서식 요약(예시 문장 포함 시 일부 문장)이 Claude API로 전송됩니다.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(note)
        lay.addWidget(bb)

    def accept(self):
        self.lib.set_config(api_key=self.key.text().strip(), model=self.model.currentText().strip() or DEFAULT_MODEL,
                            dept=self.dept.text().strip(), include_examples=self.examples.isChecked())
        super().accept()


class MainWindow(QMainWindow):
    def __init__(self, lib: Library | None = None):
        super().__init__()
        self.lib = lib or Library()
        self.worker: Worker | None = None
        self.last_saved: Path | None = None
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setWindowIcon(app_icon())
        self.resize(1180, 760)
        self.setAcceptDrops(True)
        self._build_toolbar()
        self._build_body()
        self.statusBar().showMessage("HWPX 문서를 끌어다 놓거나 [문서 추가]로 직원별 서식을 등록하세요.")
        self.refresh_employees()

    # ------------------------------------------------------------ 화면 구성
    def _build_toolbar(self):
        tb = QToolBar()
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)
        brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        tb.addWidget(brand)
        for text, slot in [("직원 추가", self.add_employee), ("문서 추가", self.add_documents),
                           ("여러 직원 문서 한꺼번에", self.add_bulk), ("샘플로 체험", self.load_samples)]:
            act = QAction(text, self)
            act.triggered.connect(slot)
            tb.addAction(act)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        act = QAction("설정", self)
        act.triggered.connect(self.open_settings)
        tb.addAction(act)

    def _build_body(self):
        page = QWidget()
        page.setObjectName("page")
        root = QHBoxLayout(page)
        root.setContentsMargins(12, 12, 12, 12)
        split = QSplitter()
        root.addWidget(split)

        # 왼쪽: 직원·문서
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 6, 0)
        lab = QLabel("직원")
        lab.setObjectName("section")
        ll.addWidget(lab)
        self.emp_list = QListWidget()
        self.emp_list.currentItemChanged.connect(lambda *_: self.on_employee_changed())
        ll.addWidget(self.emp_list, 3)
        row = QHBoxLayout()
        for text, slot in [("이름 바꾸기", self.rename_employee), ("삭제", self.remove_employee)]:
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        ll.addLayout(row)
        lab = QLabel("등록한 문서")
        lab.setObjectName("section")
        ll.addWidget(lab)
        self.doc_list = QListWidget()
        ll.addWidget(self.doc_list, 4)
        row = QHBoxLayout()
        b = QPushButton("문서 추가")
        b.clicked.connect(self.add_documents)
        row.addWidget(b)
        b = QPushButton("선택 문서 빼기")
        b.clicked.connect(self.remove_document)
        row.addWidget(b)
        ll.addLayout(row)
        split.addWidget(left)

        # 오른쪽: 탭
        self.tabs = QTabWidget()
        self.profile_view = QTextBrowser()
        self.profile_view.setOpenExternalLinks(False)
        self.tabs.addTab(self.profile_view, "대표 서식")
        self.tabs.addTab(self._build_make_tab(), "문서 만들기")
        split.addWidget(self.tabs)
        split.setSizes([300, 880])
        self.setCentralWidget(page)

    def _build_make_tab(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        form_box = QWidget()
        fl = QVBoxLayout(form_box)
        fl.setContentsMargins(14, 14, 14, 14)

        lab = QLabel("1. 무엇을 만들까요?")
        lab.setObjectName("section")
        fl.addWidget(lab)
        self.mode_template = QRadioButton("기본 템플릿 — 대표 서식 그대로, 내용은 자리표시")
        self.mode_draft = QRadioButton("주제로 초안 작성 — 이 직원의 문체로 내용까지 작성 (Claude AI)")
        self.mode_template.setChecked(True)
        grp = QButtonGroup(w)
        grp.addButton(self.mode_template)
        grp.addButton(self.mode_draft)
        self.mode_template.toggled.connect(self._mode_changed)
        fl.addWidget(self.mode_template)
        fl.addWidget(self.mode_draft)

        lab = QLabel("2. 내용")
        lab.setObjectName("section")
        fl.addWidget(lab)
        form = QFormLayout()
        self.topic = QLineEdit()
        self.topic.setPlaceholderText("예: 2027년 기술이전 활성화 추진계획")
        self.dept = QLineEdit(self.lib.config().get("dept", ""))
        self.dept.setPlaceholderText("예: 기술사업화실")
        self.length = QComboBox()
        self.length.addItems(list(LENGTHS))
        self.length.setCurrentText("1쪽")
        self.request = QPlainTextEdit()
        self.request.setPlaceholderText("꼭 들어갈 내용, 수치, 참고 자료를 붙여 넣으세요.\n"
                                        "예) 목표 450건, 기술료 40억 원 / 지역 순회 설명회 신설 / 예산 2억 원")
        self.keep_headings = QCheckBox("대표 문서의 대제목 문구(예: 추진 배경)를 그대로 남기기")
        self.keep_headings.setChecked(True)
        self.base_doc = QComboBox()
        form.addRow("제목 / 주제", self.topic)
        form.addRow("작성 부서", self.dept)
        form.addRow("분량", self.length)
        form.addRow("요청사항·자료", self.request)
        form.addRow("기준 문서", self.base_doc)
        form.addRow("", self.keep_headings)
        fl.addLayout(form)

        self.make_btn = QPushButton("문서 만들기")
        self.make_btn.setObjectName("primary")
        self.make_btn.clicked.connect(self.make_document)
        fl.addWidget(self.make_btn)
        self.result_label = QLabel("")
        self.result_label.setObjectName("hint")
        self.result_label.setWordWrap(True)
        fl.addWidget(self.result_label)
        row = QHBoxLayout()
        self.open_btn = QPushButton("한글로 열기")
        self.open_btn.clicked.connect(lambda: self.last_saved and QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self.last_saved))))
        self.folder_btn = QPushButton("저장 폴더 열기")
        self.folder_btn.clicked.connect(lambda: self.last_saved and QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self.last_saved.parent))))
        for b in (self.open_btn, self.folder_btn):
            b.setEnabled(False)
            row.addWidget(b)
        fl.addLayout(row)
        fl.addStretch(1)

        prev = QWidget()
        pl = QVBoxLayout(prev)
        pl.setContentsMargins(0, 14, 14, 14)
        lab = QLabel("미리보기 (내용 구성 — 글꼴·간격은 한글에서 대표 서식 그대로 적용됩니다)")
        lab.setObjectName("section")
        pl.addWidget(lab)
        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        self.preview = QTextBrowser()
        cl.addWidget(self.preview)
        pl.addWidget(card)

        lay.addWidget(form_box, 5)
        lay.addWidget(prev, 6)
        self._mode_changed()
        return w

    def _mode_changed(self):
        draft = self.mode_draft.isChecked()
        self.request.setEnabled(draft)
        self.length.setEnabled(draft)
        self.keep_headings.setEnabled(not draft)
        self.make_btn.setText("초안 작성하기" if draft else "템플릿 만들기")

    # ------------------------------------------------------------ 직원·문서
    def current_employee(self) -> str | None:
        it = self.emp_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def refresh_employees(self, select: str | None = None):
        select = select or self.current_employee()
        self.emp_list.blockSignals(True)
        self.emp_list.clear()
        for name in self.lib.employees():
            n = len(self.lib.documents(name))
            it = QListWidgetItem(f"{name}    문서 {n}건")
            it.setData(Qt.UserRole, name)
            self.emp_list.addItem(it)
            if name == select:
                self.emp_list.setCurrentItem(it)
        if self.emp_list.currentItem() is None and self.emp_list.count():
            self.emp_list.setCurrentRow(0)
        self.emp_list.blockSignals(False)
        self.on_employee_changed()

    def on_employee_changed(self):
        name = self.current_employee()
        self.doc_list.clear()
        self.base_doc.clear()
        self.preview.clear()
        if not name:
            self.profile_view.setHtml(self._welcome_html())
            return
        docs = self.lib.documents(name)
        for d in docs:
            self.doc_list.addItem(d.name)
        if not docs:
            self.profile_view.setHtml(f"<h2>{name}</h2><p>아직 등록한 문서가 없습니다. "
                                      "이 직원이 작성한 HWPX 문서를 끌어다 놓거나 [문서 추가]를 누르세요.</p>")
            return
        try:
            prof = self.lib.profile(name)
        except Exception as e:  # noqa: BLE001
            self.profile_view.setHtml(f"<p>분석 중 오류: {e}</p>")
            return
        self.profile_view.setHtml(profile_html(prof))
        self.base_doc.addItem("자동 — 가장 전형적인 문서 (" + prof.summary["representative"] + ")", None)
        for d in docs:
            self.base_doc.addItem(d.name, str(d))
        self.statusBar().showMessage(f"{name}: 문서 {len(docs)}건 분석 완료 · 서식 일관성 {prof.summary['consistency']}%")

    def _welcome_html(self):
        return ("<h2 style='color:#1f5f8b'>문서의달인에 오신 것을 환영합니다</h2>"
                "<p>문서 잘 쓰는 직원의 HWPX 문서를 모아 그 사람의 <b>대표 서식</b>을 뽑아 드립니다.</p>"
                "<ol><li>[직원 추가] 후 그 직원이 쓴 HWPX 문서를 여러 건 넣습니다.</li>"
                "<li>[대표 서식] 탭에서 글꼴·여백·문단 수준 체계·문체를 확인합니다.</li>"
                "<li>[문서 만들기] 탭에서 기본 템플릿을 받거나, 주제를 주고 그 직원의 문체로 초안을 받습니다.</li></ol>"
                "<p>처음이라면 [샘플로 체험]을 눌러 보세요. HWP 문서는 한글에서 '다른 이름으로 저장 → HWPX'로 바꿔 넣으면 됩니다.</p>")

    def add_employee(self):
        name, ok = QInputDialog.getText(self, "직원 추가", "직원 이름 (예: 홍길동 / 기획팀 홍길동)")
        if ok and name.strip():
            self.refresh_employees(self.lib.add_employee(name.strip()))

    def rename_employee(self):
        old = self.current_employee()
        if not old:
            return
        new, ok = QInputDialog.getText(self, "이름 바꾸기", "새 이름", text=old)
        if ok and new.strip() and new.strip() != old:
            self.refresh_employees(self.lib.rename_employee(old, new.strip()))

    def remove_employee(self):
        name = self.current_employee()
        if name and QMessageBox.question(self, "삭제", f"'{name}'과 등록한 문서를 보관함에서 지울까요?\n"
                                         "(원본 파일은 지워지지 않습니다)") == QMessageBox.Yes:
            self.lib.remove_employee(name)
            self.refresh_employees()

    def _add_files(self, name: str, files):
        errors = self.lib.add_documents(name, files)
        self.refresh_employees(name)
        if errors:
            QMessageBox.warning(self, "일부 문서를 넣지 못했습니다", "\n".join(errors))

    def add_documents(self):
        name = self.current_employee()
        if not name:
            self.add_employee()
            name = self.current_employee()
            if not name:
                return
        files, _ = QFileDialog.getOpenFileNames(self, f"{name}의 문서 선택", "", "한글 문서 (*.hwpx)")
        if files:
            self._add_files(name, files)

    def add_bulk(self, files=None):
        if not files:
            files, _ = QFileDialog.getOpenFileNames(self, "여러 직원의 문서 선택", "", "한글 문서 (*.hwpx)")
        if not files:
            return
        groups = self.lib.group_by_creator(files)
        summary = "\n".join(f"· {who}: {len(fs)}건" for who, fs in groups.items())
        if QMessageBox.question(self, "작성자별로 나눠 넣기",
                                f"문서 속성의 작성자 정보로 다음과 같이 나눕니다.\n\n{summary}\n\n진행할까요?"
                                ) != QMessageBox.Yes:
            return
        for who, fs in groups.items():
            self.lib.add_documents(who, fs)
        self.refresh_employees(next(iter(groups)))

    def remove_document(self):
        name, it = self.current_employee(), self.doc_list.currentItem()
        if name and it:
            self.lib.remove_document(name, it.text())
            self.refresh_employees(name)

    def load_samples(self):
        names = self.lib.load_samples()
        self.refresh_employees(names[0] if names else None)
        self.statusBar().showMessage(f"샘플 직원 {len(names)}명을 불러왔습니다.")

    def open_settings(self):
        if SettingsDialog(self.lib, self).exec():
            if not self.dept.text():
                self.dept.setText(self.lib.config().get("dept", ""))

    # ------------------------------------------------------------ 드래그 앤 드롭
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith(".hwpx")]
        if not files:
            QMessageBox.information(self, APP_NAME, "HWPX 파일만 넣을 수 있습니다.")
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
            QMessageBox.information(self, APP_NAME, "먼저 직원을 고르고 문서를 등록하세요.")
            return
        draft = self.mode_draft.isChecked()
        topic = self.topic.text().strip()
        cfg = self.lib.config()
        api_key = cfg.get("api_key") or os.environ.get("ANTHROPIC_API_KEY")
        if draft and not topic:
            QMessageBox.information(self, APP_NAME, "초안을 쓸 제목이나 주제를 입력하세요.")
            return
        if draft and not api_key:
            if QMessageBox.question(self, "API 키 필요",
                                    "AI 초안 작성에는 Claude API 키가 필요합니다. 지금 설정할까요?\n"
                                    "('아니요'를 누르면 대표 서식 뼈대에 주제만 넣은 초안을 만듭니다.)"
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
            return blocks, data, verify(data)

        self.make_btn.setEnabled(False)
        self.result_label.setText("Claude가 초안을 쓰는 중입니다… (보통 30초~1분)" if mode == "draft" else "만드는 중…")
        self.worker = Worker(job)
        self.worker.done.connect(lambda res: self._made(prof, topic, res))
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _made(self, prof, topic, res):
        blocks, data, issues = res
        self.make_btn.setEnabled(True)
        if issues:
            QMessageBox.warning(self, "검증 경고", "만든 문서에서 다음 문제가 발견되었습니다. 기준 문서를 바꿔 보세요.\n\n"
                                + "\n".join(issues[:10]))
        self.preview.setHtml(blocks_html(blocks, prof))
        kind = "초안" if self.mode_draft.isChecked() else "템플릿"
        stem = re.sub(r'[\\/:*?"<>|]+', "_", topic) if topic else f"{prof.name}_{kind}"
        default_dir = Path(self.lib.config().get("save_dir") or (Path.home() / "Documents"))
        if not default_dir.exists():
            default_dir = Path.home()
        path, _ = QFileDialog.getSaveFileName(self, f"{kind} 저장", str(default_dir / f"{stem}.hwpx"),
                                              "한글 문서 (*.hwpx)")
        if not path:
            self.result_label.setText(f"{kind}을 만들었지만 저장하지 않았습니다.")
            return
        if not path.lower().endswith(".hwpx"):
            path += ".hwpx"
        Path(path).write_bytes(data)
        self.lib.set_config(save_dir=str(Path(path).parent))
        self.last_saved = Path(path)
        self.open_btn.setEnabled(True)
        self.folder_btn.setEnabled(True)
        self.result_label.setText(f"저장했습니다: {path}")
        self.statusBar().showMessage(f"{kind} 저장 완료 — {date.today():%Y-%m-%d}")

    def _failed(self, msg):
        self.make_btn.setEnabled(True)
        self.result_label.setText("")
        QMessageBox.warning(self, "만들지 못했습니다", msg)


def run(argv=None) -> int:
    app = QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(QSS)
    app.setWindowIcon(app_icon())
    win = MainWindow()
    win.show()
    return app.exec()
