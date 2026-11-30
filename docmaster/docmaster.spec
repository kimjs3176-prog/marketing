# PyInstaller 빌드 설정:  pyinstaller --noconfirm docmaster.spec
# 결과: dist/문서의달인/문서의달인.exe (화면) + 문서의달인-cli.exe (명령줄)
from PyInstaller.utils.hooks import collect_data_files

datas = [("samples/*.hwpx", "samples"), ("assets/fonts/*", "assets/fonts")] + collect_data_files("hwpx")
excludes = ["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
            "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtCharts",
            "PySide6.QtDataVisualization", "PySide6.QtPdf", "PySide6.QtNetwork", "matplotlib", "numpy"]

a = Analysis(["app.py"], pathex=["."], datas=datas, excludes=excludes, noarchive=False,
             hiddenimports=["keyring.backends.Windows", "keyring.backends.fail"])
pyz = PYZ(a.pure)

gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name="문서의달인", console=False,
          icon="assets/docmaster.ico" if __import__("os").path.exists("assets/docmaster.ico") else None)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="문서의달인-cli", console=True)

coll = COLLECT(gui, cli, a.binaries, a.datas, name="문서의달인")
