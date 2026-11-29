"""직원별 서식 보관함: <데이터폴더>/employees/<이름>/*.hwpx + config.json"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

from .analyzer import DocProfile, EmployeeProfile, analyze_document
from .hwpxio import HwpxPackage

APP_NAME = "문서의달인"


def resource_path(*parts: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


def default_home() -> Path:
    if os.environ.get("DOCMASTER_HOME"):
        return Path(os.environ["DOCMASTER_HOME"])
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / APP_NAME
    return Path.home() / ".docmaster"


def safe_name(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name).strip(" .")
    return name or "이름없음"


class Library:
    def __init__(self, home: str | Path | None = None):
        self.home = Path(home) if home else default_home()
        self.emp_dir = self.home / "employees"
        self.emp_dir.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, tuple[tuple, EmployeeProfile]] = {}
        self._doc_cache: dict[tuple, DocProfile] = {}

    # ------------------------------------------------------------ 설정
    @property
    def config_path(self) -> Path:
        return self.home / "config.json"

    def config(self) -> dict:
        try:
            return json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def set_config(self, **kv) -> None:
        cfg = self.config()
        cfg.update({k: v for k, v in kv.items()})
        self.config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")

    # ------------------------------------------------------------ 직원
    def employees(self) -> list[str]:
        return sorted(p.name for p in self.emp_dir.iterdir() if p.is_dir())

    def add_employee(self, name: str) -> str:
        name = safe_name(name)
        (self.emp_dir / name).mkdir(parents=True, exist_ok=True)
        return name

    def remove_employee(self, name: str) -> None:
        shutil.rmtree(self.emp_dir / name, ignore_errors=True)
        self._cache.pop(name, None)

    def rename_employee(self, old: str, new: str) -> str:
        new = safe_name(new)
        (self.emp_dir / old).rename(self.emp_dir / new)
        self._cache.pop(old, None)
        return new

    def documents(self, name: str) -> list[Path]:
        d = self.emp_dir / name
        return sorted(d.glob("*.hwpx")) if d.exists() else []

    def add_documents(self, name: str, paths) -> list[str]:
        """문서를 복사해 넣는다. 열 수 없는 파일은 (파일명, 사유) 로 돌려준다."""
        target = self.emp_dir / self.add_employee(name)
        errors = []
        for src in map(Path, paths):
            if src.suffix.lower() not in (".hwpx", ".hwp"):
                errors.append(f"{src.name}: 한글 문서(.hwpx, .hwp)만 넣을 수 있습니다.")
                continue
            try:
                pkg = HwpxPackage.open(src)              # .hwp 는 여기서 HWPX 로 변환된다
                analyze_document(src, pkg)
            except Exception as e:  # noqa: BLE001
                errors.append(f"{src.name}: 분석할 수 없는 문서입니다 ({e}).")
                continue
            data = src.read_bytes() if src.suffix.lower() == ".hwpx" else pkg.to_bytes()
            dst = target / f"{src.stem}.hwpx"
            i = 2
            while dst.exists() and dst.read_bytes() != data:
                dst = target / f"{src.stem} ({i}).hwpx"
                i += 1
            dst.write_bytes(data)
        self._cache.pop(name, None)
        return errors

    def remove_document(self, name: str, filename: str) -> None:
        (self.emp_dir / name / filename).unlink(missing_ok=True)
        self._cache.pop(name, None)

    def group_by_creator(self, paths) -> dict[str, list[Path]]:
        """문서 속성의 작성자(creator)로 직원을 추정한다."""
        groups: dict[str, list[Path]] = {}
        for p in map(Path, paths):
            try:
                who = analyze_document(p).creator or "작성자 미상"
            except Exception:  # noqa: BLE001
                who = "작성자 미상"
            groups.setdefault(who, []).append(p)
        return groups

    def load_samples(self) -> list[str]:
        sample_dir = resource_path("samples")
        groups = self.group_by_creator(sorted(sample_dir.glob("*.hwpx")))
        for who, files in groups.items():
            self.add_documents(f"(샘플) {who}", files)
        return [f"(샘플) {w}" for w in groups]

    # ------------------------------------------------------------ 분석
    def doc_profile(self, path: Path) -> DocProfile:
        st = path.stat()
        key = (str(path), st.st_mtime, st.st_size)
        if key not in self._doc_cache:
            self._doc_cache[key] = analyze_document(path)
        return self._doc_cache[key]

    def profile(self, name: str) -> EmployeeProfile | None:
        docs = self.documents(name)
        if not docs:
            return None
        sig = tuple((d.name, d.stat().st_mtime, d.stat().st_size) for d in docs)
        hit = self._cache.get(name)
        if hit and hit[0] == sig:
            return hit[1]
        prof = EmployeeProfile.build(name, [self.doc_profile(d) for d in docs])
        self._cache[name] = (sig, prof)
        return prof
