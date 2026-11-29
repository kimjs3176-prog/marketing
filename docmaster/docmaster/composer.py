"""대표 문서의 실제 문단(문단모양·글자모양)을 복제해 새 HWPX 문서를 조립한다.

문서 내용은 Block 목록으로 표현한다.
    title  제목            meta  작성일·부서 줄
    item   머리기호 문단 (level 1 = 대제목)
    note   ※ 참고          body  일반 문단
    table  표 (rows)       empty 빈 줄
"""
from __future__ import annotations

import copy
import re
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from . import analyzer as az
from .hwpxio import (HH, HP, OPF, HwpxPackage, cell_paragraphs, iter_cells, local, parse_xml, run_texts, set_t,
                     t_text, tables_in, to_bytes)

ROMAN = ["Ⅰ", "Ⅱ", "Ⅲ", "Ⅳ", "Ⅴ", "Ⅵ", "Ⅶ", "Ⅷ", "Ⅸ", "Ⅹ"]
ROMAN_A = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
KOR = "가나다라마바사아자차카타파하"

DROP_IN_RUN = {"secPr", "ctrl", "pic", "container", "ole", "equation", "rect", "ellipse", "arc", "polygon",
               "curve", "connectLine", "line", "textart", "video", "chart", "compose", "dutmal"}
KEEP_SECTION_CTRL = {"header", "footer", "pageNum", "pageHiding", "colPr", "newNum"}


@dataclass
class Block:
    kind: str
    text: str = ""
    level: int = 1
    rows: list[list[str]] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "Block":
        return cls(kind=d.get("kind", "body"), text=str(d.get("text", "")).replace("\n", " ").strip(),
                   level=max(1, int(d.get("level") or 1)),
                   rows=[[str(c) for c in r] for r in (d.get("rows") or [])])


def number_marker(key: str, n: int) -> str:
    i = max(n, 1) - 1
    table = {
        "Ⅰ.": lambda: f"{ROMAN[i % 10]}.", "I.": lambda: f"{ROMAN_A[i % 10]}.",
        "1.": lambda: f"{n}.", "1)": lambda: f"{n})", "(1)": lambda: f"({n})",
        "가.": lambda: f"{KOR[i % 14]}.", "가)": lambda: f"{KOR[i % 14]})", "(가)": lambda: f"({KOR[i % 14]})",
        "①": lambda: chr(0x2460 + i % 20), "❶": lambda: chr(0x2776 + i % 10),
    }
    if key in table:
        return table[key]()
    if key.startswith("auto-"):
        return ""          # 한글 자동 번호/글머리표가 붙는다
    return key             # □ ○ - ※ 같은 기호


def _marker_parts(text: str):
    for _, rx in az._MARKER_RE:
        m = rx.match(text)
        if m:
            return m.group(1), m.group(3)
    m = az._SYMBOL_RE.match(text)
    if m:
        return m.group(1), m.group(3)
    return "", ""


def fill_paragraph(p, old_prefix_len: int, new_prefix: str, content: str) -> None:
    """문단의 글자 요소에 새 텍스트를 넣는다. 머리기호 부분과 본문 부분의 글자모양은 각각 유지한다."""
    ts = run_texts(p)
    if not ts:
        run = next((r for r in p if local(r) == "run"), None)
        if run is None:
            run = p.makeelement(f"{{{HP}}}run", {"charPrIDRef": "0"})
            p.append(run)
        ts = [run.makeelement(f"{{{HP}}}t", {})]
        run.append(ts[0])
    pos, prefix_t, content_t = 0, None, None
    for t in ts:
        s = t_text(t)
        start, end = pos, pos + len(s)
        pos = end
        if prefix_t is None and old_prefix_len > 0 and start < old_prefix_len and s:
            prefix_t = t
        if content_t is None and end > old_prefix_len and s[max(0, old_prefix_len - start):].strip():
            content_t = t
    if content_t is None:
        content_t = prefix_t or ts[0]
    for t in ts:
        set_t(t, "")
    if prefix_t is None or prefix_t is content_t:
        set_t(content_t, new_prefix + content)
    else:
        set_t(prefix_t, new_prefix)
        set_t(content_t, content)


def _sanitize(el) -> None:
    for e in list(el.iter(f"{{{HP}}}linesegarray")):
        e.getparent().remove(e)
    for p in el.iter(f"{{{HP}}}p"):
        p.set("pageBreak", "0")
        p.set("columnBreak", "0")
        for run in [r for r in p if local(r) == "run"]:
            for c in list(run):
                if local(c) in DROP_IN_RUN:
                    run.remove(c)


def _blank_png(w: int = 120, h: int = 170) -> bytes:
    raw = b"".join(b"\x00" + b"\xff\xff\xff" * w for _ in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


class Composer:
    def __init__(self, base: az.DocProfile):
        self.doc = base
        self.pkg = HwpxPackage.open(base.path)
        self.sec_path = self.pkg.section_paths()[0]
        self.sec = parse_xml(self.pkg.files[self.sec_path])
        self.top = [p for p in self.sec if local(p) == "p"]
        self.level_keys = [lv["key"] for lv in base.levels]
        self.slots: dict[str, az.Para] = {}
        for para in base.paragraphs:
            self.slots.setdefault(para.role, para)
        self._tbl_id = 1000

    # ------------------------------------------------------------ 슬롯
    @property
    def depth(self) -> int:
        return len(self.level_keys)

    def _proto(self, role: str) -> az.Para | None:
        return self.slots.get(role)

    def _clone(self, para: az.Para):
        el = copy.deepcopy(self.top[para.index])
        _sanitize(el)
        if para.kind != "table":
            for run in [r for r in el if local(r) == "run"]:
                for c in list(run):
                    if local(c) == "tbl":
                        run.remove(c)
        return el

    def _text_para(self, para: az.Para, prefix_key: str | None, content: str, counter: int = 1):
        el = self._clone(para)
        old_len = para.marker[2] if para.marker else 0
        if prefix_key is None:
            new_prefix = ""
        else:
            lead, sep = _marker_parts(para.text) if para.marker else ("", "")
            mark = number_marker(prefix_key, counter)
            new_prefix = (lead + mark + (sep or " ")) if mark else ""
        fill_paragraph(el, old_len, new_prefix, content)
        return el

    def _first_cell_para(self, el):
        tbl = tables_in(el)[0]
        cells = list(iter_cells(tbl))
        for tc in cells:
            ps = cell_paragraphs(tc)
            for p in ps:
                fill_paragraph(p, 0, "", "")
        return cell_paragraphs(cells[0])[0] if cells and cell_paragraphs(cells[0]) else None

    # ------------------------------------------------------------ 블록 → 문단
    def make_title(self, text: str):
        proto = self._proto("title")
        if proto is None:
            proto = self._proto("L1") or self._proto("body") or next(p for p in self.doc.paragraphs if p.kind == "p")
            return self._text_para(proto, None, text)
        if proto.kind == "table":
            el = self._clone(proto)
            for t in run_texts(el):
                set_t(t, "")
            p = self._first_cell_para(el)
            if p is not None:
                fill_paragraph(p, 0, "", text)
            return el
        return self._text_para(proto, None, text)

    def make_item(self, level: int, text: str, counter: int):
        if self.depth == 0:
            return self.make_body(text)
        level = min(level, self.depth)
        proto = self._proto(f"L{level}")
        return self._text_para(proto, self.level_keys[level - 1], text, counter)

    def make_note(self, text: str):
        proto = self._proto("note")
        if proto is not None:
            return self._text_para(proto, proto.marker[0], text)
        base = self._proto(f"L{self.depth}") if self.depth else self._proto("body")
        el = self._text_para(base, None, "※ " + text) if base else None
        return el

    def make_body(self, text: str):
        proto = self._proto("body") or (self._proto(f"L{self.depth}") if self.depth else None) \
            or self._proto("meta") or next(p for p in self.doc.paragraphs if p.kind == "p")
        return self._text_para(proto, None, text)

    def make_meta(self, text: str):
        proto = self._proto("meta")
        if proto is None:
            return None
        return self._text_para(proto, None, text)

    def make_empty(self):
        proto = self._proto("empty") or self._proto("body")
        if proto is None:
            return None
        el = self._clone(proto)
        for t in run_texts(el):
            set_t(t, "")
        for run in [r for r in el if local(r) == "run"]:
            for c in list(run):
                if local(c) == "tbl":
                    run.remove(c)
        return el

    def make_table(self, rows: list[list[str]]):
        rows = [r for r in rows if r] or [[""]]
        ncol = max(len(r) for r in rows)
        rows = [r + [""] * (ncol - len(r)) for r in rows]
        proto = self._proto("table")
        if proto is None:
            return [self.make_body(" | ".join(r)) for r in rows]
        el = self._clone(proto)
        for t in run_texts(el):
            set_t(t, "")
        tbl = tables_in(el)[0]
        trs = [tr for tr in tbl if local(tr) == "tr"]
        head_tc = next(iter_cells(tbl))
        body_tc = next((tc for tc in trs[1] if local(tc) == "tc"), head_tc) if len(trs) > 1 else head_tc
        sz = tbl.find(f"{{{HP}}}sz")
        total_w = int(sz.get("width", "40000")) if sz is not None else 40000
        col_w = total_w // ncol
        total_h = 0
        anchor = trs[0].getprevious()
        for tr in trs:
            tbl.remove(tr)
        new_trs = []
        for ri, row in enumerate(rows):
            tr = tbl.makeelement(f"{{{HP}}}tr", {})
            for ci, value in enumerate(row):
                tc = copy.deepcopy(head_tc if ri == 0 else body_tc)
                tc.set("header", "1" if ri == 0 else "0")
                for e in tc:
                    if local(e) == "cellAddr":
                        e.set("colAddr", str(ci))
                        e.set("rowAddr", str(ri))
                    elif local(e) == "cellSpan":
                        e.set("colSpan", "1")
                        e.set("rowSpan", "1")
                    elif local(e) == "cellSz":
                        e.set("width", str(col_w if ci < ncol - 1 else total_w - col_w * (ncol - 1)))
                        if ci == 0:
                            total_h += int(e.get("height", "1800"))
                ps = cell_paragraphs(tc)
                for extra in ps[1:]:
                    extra.getparent().remove(extra)
                if ps:
                    fill_paragraph(ps[0], 0, "", value)
                tr.append(tc)
            new_trs.append(tr)
        for tr in reversed(new_trs):
            if anchor is not None:
                anchor.addnext(tr)
            else:
                tbl.insert(0, tr)
        # addnext 는 역순 삽입이 필요하다 → 위에서 역순으로 넣어 원래 순서가 된다
        tbl.set("rowCnt", str(len(rows)))
        tbl.set("colCnt", str(ncol))
        self._tbl_id += 1
        tbl.set("id", str(self._tbl_id))
        if sz is not None:
            sz.set("height", str(total_h or int(sz.get("height", "0"))))
        return el

    # ------------------------------------------------------------ 조립
    def _section_runs(self):
        """구역 정의(secPr)·단 설정·머리말/꼬리말·쪽 번호 같은 조판 부호는 그대로 가져간다."""
        runs = []
        first = self.top[0]
        for run in first:
            if local(run) == "run" and any(local(c) in ("secPr", "ctrl") for c in run):
                r = copy.deepcopy(run)
                for c in list(r):
                    if local(c) == "t":
                        r.remove(c)
                    elif local(c) == "ctrl" and not any(local(x) in KEEP_SECTION_CTRL for x in c):
                        r.remove(c)
                runs.append(r)
        for p in self.top[1:]:
            for run in p:
                if local(run) != "run":
                    continue
                ctrls = [c for c in run if local(c) == "ctrl" and any(local(x) in {"header", "footer", "pageNum"}
                                                                      for x in c)]
                if ctrls:
                    r = run.makeelement(f"{{{HP}}}run", {"charPrIDRef": run.get("charPrIDRef", "0")})
                    for c in ctrls:
                        r.append(copy.deepcopy(c))
                    runs.append(r)
        return runs

    def compose(self, blocks: list[Block], title_for_meta: str = "") -> bytes:
        paras = []
        counters: dict[int, int] = {}
        for b in blocks:
            if b.kind == "title":
                el = self.make_title(b.text)
            elif b.kind == "meta":
                el = self.make_meta(b.text)
            elif b.kind == "item":
                lvl = min(b.level, self.depth) if self.depth else 1
                counters[lvl] = counters.get(lvl, 0) + 1
                for deeper in [k for k in counters if k > lvl]:
                    counters[deeper] = 0
                el = self.make_item(lvl, b.text, counters[lvl])
            elif b.kind == "note":
                el = self.make_note(b.text)
            elif b.kind == "table":
                el = self.make_table(b.rows)
            elif b.kind == "empty":
                el = self.make_empty()
            else:
                el = self.make_body(b.text)
            if el is None:
                continue
            paras.extend(el if isinstance(el, list) else [el])
        if not paras:
            paras = [self.make_body("")]

        # 첫 문단 앞에 구역 정의를 넣는다
        first = paras[0]
        for i, r in enumerate(self._section_runs()):
            first.insert(i, r)

        sec = copy.deepcopy(self.sec)
        for c in list(sec):
            sec.remove(c)
        for p in paras:
            sec.append(p)
        return self._package(sec, blocks, title_for_meta)

    def _package(self, sec, blocks: list[Block], title: str) -> bytes:
        files = dict(self.pkg.files)
        files[self.sec_path] = to_bytes(sec)

        hpf = parse_xml(files["Contents/content.hpf"])
        manifest = hpf.find(f"{{{OPF}}}manifest")
        spine = hpf.find(f"{{{OPF}}}spine")
        # 첫 구역만 남긴다
        for other in self.pkg.section_paths()[1:]:
            files.pop(other, None)
            for it in list(manifest):
                if it.get("href") == other:
                    for ref in list(spine):
                        if ref.get("idref") == it.get("id"):
                            spine.remove(ref)
                    manifest.remove(it)
        header = files["Contents/header.xml"]
        header = re.sub(rb'secCnt="\d+"', b'secCnt="1"', header, count=1)
        files["Contents/header.xml"] = header

        # 쓰지 않는 그림(BinData)은 뺀다 — 원본 문서의 이미지가 새 문서에 남지 않도록
        used = set()
        for name, data in files.items():
            if name.endswith(".xml") and name.startswith("Contents/"):
                used.update(m.decode() for m in re.findall(rb'binaryItemIDRef="([^"]+)"', data))
        for it in list(manifest):
            href = it.get("href", "")
            if href.startswith("BinData/") and it.get("id") not in used:
                manifest.remove(it)
                files.pop(href, None)
        for name in [n for n in files if n.startswith("BinData/")]:
            if not any(it.get("href") == name for it in manifest):
                files.pop(name)

        t = hpf.find(f".//{{{OPF}}}title")
        if t is not None:
            t.text = title
        for m in hpf.iter(f"{{{OPF}}}meta"):
            if m.get("name") in ("subject", "description", "keyword"):
                m.text = None
        files["Contents/content.hpf"] = to_bytes(hpf)

        text = "\r\n".join(b.text for b in blocks if b.text)
        if "Preview/PrvText.txt" in files:
            files["Preview/PrvText.txt"] = text[:1024].encode("utf-8")
        if "Preview/PrvImage.png" in files:
            files["Preview/PrvImage.png"] = _blank_png()
        if "settings.xml" in files:
            files["settings.xml"] = re.sub(rb'(<ha:CaretPosition[^>]*?)listIDRef="\d+" paraIDRef="\d+" pos="\d+"',
                                           rb'\1listIDRef="0" paraIDRef="0" pos="0"', files["settings.xml"])
        return HwpxPackage(files).to_bytes()


# ---------------------------------------------------------------- 기본 템플릿
PLACEHOLDER = {1: "[대제목]", 2: "[핵심 내용을 한 줄로 작성]", 3: "[세부 내용·근거·수치]", 4: "[보충 설명]"}


def template_blocks(doc: az.DocProfile, keep_headings: bool = True, title: str | None = None) -> list[Block]:
    """대표 문서의 흐름을 그대로 따라가며 내용만 자리표시로 바꾼 뼈대를 만든다."""
    blocks: list[Block] = []
    prev_role, run_len = None, 0
    for p in doc.paragraphs:
        role = p.role
        if role == prev_role and role != "L1":
            run_len += 1
            if run_len >= 2:
                continue
        else:
            prev_role, run_len = role, 0
        if p.index == 0 and role == "empty":
            continue
        if role == "title":
            blocks.append(Block("title", title or "[문서 제목]"))
        elif role == "meta":
            blocks.append(Block("meta", "[작성일 · 작성 부서]"))
        elif role.startswith("L"):
            lvl = int(role[1:])
            if lvl == 1 and keep_headings and 0 < len(p.content) <= 25:
                text = p.content
            else:
                text = PLACEHOLDER.get(lvl, PLACEHOLDER[4])
            blocks.append(Block("item", text, level=lvl))
        elif role == "note":
            blocks.append(Block("note", "[참고 사항]"))
        elif role == "table":
            src = p.table["texts"] if p.table else [[""]]
            head = [c if len(c) <= 15 else "" for c in src[0]] if src else [""]
            body = [["" for _ in head] for _ in range(min(max(len(src) - 1, 1), 3))]
            blocks.append(Block("table", rows=[head] + body))
        elif role == "empty":
            if blocks and blocks[-1].kind != "empty":
                blocks.append(Block("empty"))
        else:
            blocks.append(Block("body", "[본문 내용]"))
    if not any(b.kind == "title" for b in blocks):
        blocks.insert(0, Block("title", title or "[문서 제목]"))
    return blocks


def write(path: str | Path, data: bytes) -> Path:
    path = Path(path)
    path.write_bytes(data)
    return path
