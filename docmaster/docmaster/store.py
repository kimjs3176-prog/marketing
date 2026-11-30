"""직원별 서식 보관함: <데이터폴더>/employees/<이름>/*.hwpx + config.json"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from datetime import date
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
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name)
    name = re.sub(r"\.{2,}", "_", name).strip(" ._")
    return name or "이름없음"


PACK_EXT = ".dmpack"
PACK_FORMAT = "docmaster-pack"
PACK_MAX_FILES = 200
PACK_MAX_BYTES = 300 * 1024 * 1024


def read_pack(src: str | Path) -> tuple[dict[str, bytes], dict]:
    """.dmpack 을 안전하게 읽는다: manifest.json 과 docs/*.hwpx 만, 경로 조작·과대 파일 거부."""
    try:
        z = zipfile.ZipFile(src)
    except zipfile.BadZipFile as e:
        raise ValueError("대표 서식 꾸러미(.dmpack) 파일이 아닙니다.") from e
    with z:
        try:
            manifest = json.loads(z.read("manifest.json").decode("utf-8"))
        except (KeyError, ValueError) as e:
            raise ValueError("꾸러미에 manifest.json 이 없거나 깨졌습니다.") from e
        if manifest.get("format") != PACK_FORMAT:
            raise ValueError("문서의달인 대표 서식 꾸러미가 아닙니다.")
        infos = [i for i in z.infolist() if not i.is_dir() and i.filename != "manifest.json"]
        if len(infos) > PACK_MAX_FILES or sum(i.file_size for i in infos) > PACK_MAX_BYTES:
            raise ValueError("꾸러미가 너무 큽니다.")
        files = {}
        for i in infos:
            parts = i.filename.split("/")
            if len(parts) != 2 or parts[0] != "docs" or not parts[1].lower().endswith(".hwpx") \
                    or parts[1] in ("", ".", "..") or "\\" in parts[1] or ":" in parts[1]:
                continue                                    # 엉뚱한 경로·파일은 무시
            files[safe_name(parts[1])] = z.read(i)
    if not files:
        raise ValueError("꾸러미에 문서가 없습니다.")
    return files, manifest


class Library:
    def __init__(self, home: str | Path | None = None):
        self.home = Path(home) if home else default_home()      # 개인 설정(API 키 등)은 늘 이 PC에
        self.home.mkdir(parents=True, exist_ok=True)
        shared = self.config().get("library_dir")
        self.emp_dir = Path(shared) if shared and Path(shared).is_dir() else self.home / "employees"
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

    def del_config(self, key: str) -> None:
        cfg = self.config()
        cfg.pop(key, None)
        self.config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")

    # ------------------------------------------------------------ 보관함 위치 (팀 공유 폴더)
    def set_library_dir(self, path: str | Path | None) -> Path:
        """직원 서식 보관함을 다른 폴더(예: 팀 공유 드라이브)로 바꾼다. None 이면 이 PC 기본 위치."""
        if path:
            target = Path(path)
            target.mkdir(parents=True, exist_ok=True)
            self.set_config(library_dir=str(target))
        else:
            self.del_config("library_dir")
            target = self.home / "employees"
            target.mkdir(parents=True, exist_ok=True)
        self.emp_dir = target
        self._cache.clear()
        return target

    # ------------------------------------------------------------ 대표 서식 꾸러미 (.dmpack)
    def export_pack(self, name: str, dest: str | Path) -> Path:
        """직원의 등록 문서와 분석 요약을 .dmpack(zip) 하나로 묶는다."""
        dest = Path(dest)
        if dest.suffix.lower() != PACK_EXT:
            dest = dest.with_suffix(PACK_EXT)
        docs = self.documents(name)
        prof = self.profile(name)
        manifest = {"format": PACK_FORMAT, "version": 1, "employee": name, "created": date.today().isoformat(),
                    "app": "문서의달인", "docs": [d.name for d in docs],
                    "summary": {k: prof.summary[k] for k in ("doc_count", "representative", "consistency")} if prof else {}}
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
            for d in docs:
                z.write(d, f"docs/{d.name}")
        return dest

    def import_pack(self, src: str | Path, name: str | None = None) -> tuple[str, list[str]]:
        """.dmpack 을 보관함에 넣는다. 같은 이름 직원이 있으면 문서를 합친다. (직원 이름, 오류 목록)"""
        files, manifest = read_pack(src)
        who = safe_name(name or manifest.get("employee") or Path(src).stem)
        with tempfile.TemporaryDirectory() as td:
            paths = []
            for fname, data in files.items():
                p = Path(td) / fname
                p.write_bytes(data)
                paths.append(p)
            errors = self.add_documents(who, paths)
        return who, errors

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
