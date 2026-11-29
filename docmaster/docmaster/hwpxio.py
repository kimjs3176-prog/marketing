"""HWPX 패키지(zip + OWPML XML) 읽기·쓰기 공용 도구."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

from lxml import etree

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
HH = "http://www.hancom.co.kr/hwpml/2011/head"
HS = "http://www.hancom.co.kr/hwpml/2011/section"
HC = "http://www.hancom.co.kr/hwpml/2011/core"
OPF = "http://www.idpf.org/2007/opf/"
NS = {"hp": HP, "hh": HH, "hs": HS, "hc": HC, "opf": OPF}

XML_DECL = b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
_PARSER = etree.XMLParser(remove_blank_text=False, resolve_entities=False, no_network=True, huge_tree=True)

HWPUNIT_PER_MM = 7200 / 25.4


def local(el) -> str:
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def parse_xml(data: bytes):
    return etree.fromstring(data, _PARSER)


def to_bytes(root) -> bytes:
    return XML_DECL + etree.tostring(root, encoding="utf-8")


class HwpxPackage:
    """zip 안의 파일을 순서대로 보관한다 (mimetype 은 항상 첫 번째, 무압축)."""

    def __init__(self, files: dict[str, bytes]):
        self.files = files

    @classmethod
    def open(cls, source: str | Path | bytes) -> "HwpxPackage":
        data = source if isinstance(source, bytes) else Path(source).read_bytes()
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        except zipfile.BadZipFile as e:
            raise ValueError("HWPX(zip) 형식이 아닙니다. 한글에서 'HWPX'로 저장한 파일인지 확인하세요.") from e
        if "Contents/header.xml" not in files:
            raise ValueError("HWPX 문서가 아닙니다 (Contents/header.xml 없음).")
        return cls(files)

    # -- content.hpf
    def hpf(self):
        return parse_xml(self.files["Contents/content.hpf"])

    def section_paths(self) -> list[str]:
        hpf = self.hpf()
        items = {i.get("id"): i.get("href") for i in hpf.iter(f"{{{OPF}}}item")}
        paths = []
        for ref in hpf.iter(f"{{{OPF}}}itemref"):
            href = items.get(ref.get("idref"), "")
            if "section" in href.lower():
                paths.append(href)
        if not paths:
            paths = sorted(n for n in self.files if n.startswith("Contents/section") and n.endswith(".xml"))
        return paths

    def metadata(self) -> dict[str, str]:
        meta: dict[str, str] = {}
        try:
            hpf = self.hpf()
        except Exception:  # noqa: BLE001
            return meta
        t = hpf.find(".//opf:title", NS)
        if t is not None and (t.text or "").strip():
            meta["title"] = t.text.strip()
        for m in hpf.iter(f"{{{OPF}}}meta"):
            if (m.text or "").strip():
                meta[m.get("name", "")] = m.text.strip()
        return meta

    def to_bytes(self) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            if "mimetype" in self.files:
                z.writestr(zipfile.ZipInfo("mimetype"), self.files["mimetype"], compress_type=zipfile.ZIP_STORED)
            for name, data in self.files.items():
                if name == "mimetype":
                    continue
                z.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
        return buf.getvalue()


# ---------------------------------------------------------------- 문단 텍스트
def run_texts(p) -> list:
    """문단에 직접 속한 글자 요소(hp:run > hp:t) 목록. 표·글상자 안 문단은 제외."""
    out = []
    for run in p:
        if local(run) != "run":
            continue
        for c in run:
            if local(c) == "t":
                out.append(c)
    return out


def t_text(t) -> str:
    parts = [t.text or ""]
    for c in t:
        name = local(c)
        if name == "tab":
            parts.append("\t")
        elif name in ("lineBreak",):
            parts.append(" ")
        parts.append(c.tail or "")
    return "".join(parts)


def para_text(p) -> str:
    return "".join(t_text(t) for t in run_texts(p))


def set_t(t, value: str) -> None:
    for c in list(t):
        t.remove(c)
    t.text = value


def tables_in(p) -> list:
    return [c for run in p if local(run) == "run" for c in run if local(c) == "tbl"]


def iter_cells(tbl):
    for tr in tbl:
        if local(tr) != "tr":
            continue
        for tc in tr:
            if local(tc) == "tc":
                yield tc


def cell_paragraphs(tc) -> list:
    sub = next((c for c in tc if local(c) == "subList"), None)
    return [] if sub is None else [p for p in sub if local(p) == "p"]


def cell_text(tc) -> str:
    return " ".join(para_text(p) for p in cell_paragraphs(tc)).strip()
