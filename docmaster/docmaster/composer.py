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
from .hwpxio import (HC, HH, HP, OPF, HwpxPackage, cell_paragraphs, cell_text, iter_cells, local, para_text, parse_xml, run_texts, set_t,
                     t_text, tables_in, to_bytes)

ROMAN = ["Ⅰ", "Ⅱ", "Ⅲ", "Ⅳ", "Ⅴ", "Ⅵ", "Ⅶ", "Ⅷ", "Ⅸ", "Ⅹ"]
ROMAN_A = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
KOR = "가나다라마바사아자차카타파하"

DROP_IN_RUN = {"secPr", "ctrl", "pic", "container", "ole", "equation", "rect", "ellipse", "arc", "polygon",
               "curve", "connectLine", "line", "textart", "video", "chart", "compose", "dutmal"}
KEEP_SECTION_CTRL = {"header", "footer", "pageNum", "pageHiding", "colPr", "newNum"}


NUM_RE = re.compile(r"^[\s+\-−△▲▼]*[\d][\d,.]*\s*(%p?|건|개|개사|명|곳|회|배|점|톤|ha|㎡|kg|시간|일|개월|년|"
                    r"원|천\s?원|만\s?원|백만\s?원|억\s?원|조\s?원)?\s*$")
EMPH_RE = re.compile(r"\*\*[^*]+\*\*")
FOOTNOTE_RE = re.compile(r"\[\^([^\]]+)\]")        # 문장 뒤 [^각주 내용]


def strip_emph(text: str) -> str:
    return FOOTNOTE_RE.sub("", text.replace("**", ""))


LONG_CELL = 24          # 이보다 긴(한글 12자 넘는) 본문 칸은 왼쪽 정렬
TOTAL_RE = re.compile(r"^\s*(합\s*계|총\s*계|소\s*계|계|total|sum)\s*$", re.I)


def _visual_len(text: str) -> int:
    return sum(2 if ord(ch) > 0x2E7F else 1 for ch in text)


def column_widths(rows: list[list[str]], total: int) -> list[int]:
    """열 너비를 내용 길이에 비례해 나눈다. 아주 짧은 열도 최소 폭은 둔다."""
    ncol = len(rows[0])
    weights = []
    for ci in range(ncol):
        w = max(_visual_len(r[ci]) for r in rows)
        weights.append(min(max(w, 6), 40))
    s_ = sum(weights)
    widths = [int(total * w / s_) for w in weights]
    widths[-1] = total - sum(widths[:-1])
    return widths


@dataclass
class Block:
    kind: str
    text: str = ""
    level: int = 1
    rows: list[list[str]] = field(default_factory=list)
    header: bool = True        # 표: 첫 행이 머리행인가 (항목|내용 표는 False)
    name: str = ""             # label: 수신·제목·붙임 …
    page_break: bool = False   # 이 블록부터 새 쪽
    size: tuple = ()           # figure: 원본 그림 크기 (가로, 세로 HWPUNIT)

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
        self.sec_path = base.section if base.section in self.pkg.files else self.pkg.section_paths()[0]
        self.sec = parse_xml(self.pkg.files[self.sec_path])
        self.top = [p for p in self.sec if local(p) == "p"]
        self.level_keys = [lv["key"] for lv in base.levels]
        self.slots: dict[str, az.Para] = {}
        for para in base.paragraphs:
            self.slots.setdefault(para.role, para)
        self._tbl_id = 1000
        self.header = parse_xml(self.pkg.files["Contents/header.xml"])
        self._derived: dict = {}
        # 맨 앞 머리 표(결재란·기관 띠)는 본뜰 표에서 뺀다
        self.table_protos = [p for p in base.paragraphs if p.role == "table" and p.table
                             and not (p is base.paragraphs[0])]
        # 수준별 강조(굵은 핵심어) 글자모양 — 그 직원이 실제로 쓴 모양
        self.emph_chars: dict[str, str] = {}
        for p in base.paragraphs:
            if p.emph and p.role not in self.emph_chars:
                self.emph_chars[p.role] = p.emph[0]
        self.label_protos = {}
        for p in base.paragraphs:
            if p.role == "label":
                self.label_protos.setdefault(az.label_name(p.text), p)

    def _table_proto(self, rows: list[list[str]]) -> az.Para | None:
        """만들 표와 모양이 가장 비슷한 원본 표: 한 칸 상자 / 한 줄 상자 / 여러 줄 자료 표."""
        if not self.table_protos:
            return None
        nrow, ncol = len(rows), max(len(r) for r in rows)
        def kind(r, c):
            return "box" if r == 1 and c == 1 else ("strip" if r == 1 else "grid")
        want = kind(nrow, ncol)
        same = [p for p in self.table_protos if kind(p.table["rows"], p.table["cols"]) == want]
        if want == "grid":
            same.sort(key=lambda p: (p.table["head_fill"] is None, abs(p.table["cols"] - ncol), -p.table["rows"]))
        elif want == "strip":
            same.sort(key=lambda p: abs(p.table["cols"] - ncol))
        return (same or self.table_protos)[0]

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
        el = self._text_para_plain(para, prefix_key, content, counter)
        if EMPH_RE.search(content):
            self._apply_emphasis(el, para.role)
        if FOOTNOTE_RE.search(content):
            self._apply_footnotes(el)
        return el

    # ------------------------------------------------------------ 각주
    def _footnote_ctrl(self, text: str):
        """각주 개체: 직원 문서의 각주가 있으면 그 모양을, 없으면 한글 기본 '각주' 스타일로."""
        self._fn_no = getattr(self, "_fn_no", 0) + 1
        proto = next((c for c in self.sec.iter(f"{{{HP}}}ctrl") if any(local(x) == "footNote" for x in c)), None)
        if proto is not None:
            ctrl = copy.deepcopy(proto)
            fn = next(x for x in ctrl if local(x) == "footNote")
            p = next(fn.iter(f"{{{HP}}}p"))
            sub = p.getparent()
            for extra in [q for q in sub if local(q) == "p" and q is not p]:
                sub.remove(extra)
            for e in list(p.iter(f"{{{HP}}}linesegarray")):
                e.getparent().remove(e)
            ts = run_texts(p)
            for t in ts:
                set_t(t, "")
            if ts:
                set_t(ts[-1], " " + text if not text.startswith(" ") else text)
            else:
                run = next((r for r in p if local(r) == "run"), None)
                tt = run.makeelement(f"{{{HP}}}t", {})
                tt.text = " " + text
                run.append(tt)
        else:
            style = next((st for st in self.header.iter(f"{{{HH}}}style") if st.get("name") == "각주"), None)
            ppr = style.get("paraPrIDRef", "0") if style is not None else "0"
            cpr = style.get("charPrIDRef", "0") if style is not None else "0"
            sid = style.get("id", "0") if style is not None else "0"
            xml = (f'<hp:ctrl xmlns:hp="{HP}"><hp:footNote number="1" suffixChar="41" instId="0">'
                   '<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="TOP" linkListIDRef="0" '
                   'linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">'
                   f'<hp:p id="0" paraPrIDRef="{ppr}" styleIDRef="{sid}" pageBreak="0" columnBreak="0" merged="0">'
                   f'<hp:run charPrIDRef="{cpr}"><hp:ctrl><hp:autoNum num="1" numType="FOOTNOTE">'
                   '<hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/>'
                   '</hp:autoNum></hp:ctrl><hp:t></hp:t></hp:run></hp:p></hp:subList></hp:footNote></hp:ctrl>')
            ctrl = parse_xml(xml.encode())
            set_t(run_texts(next(ctrl.iter(f"{{{HP}}}p")))[0], " " + text)
        fn = next(x for x in ctrl if local(x) == "footNote")
        fn.set("number", str(self._fn_no))
        fn.set("instId", str(1900000000 + self._fn_no))
        for an in fn.iter(f"{{{HP}}}autoNum"):
            an.set("num", str(self._fn_no))
        return ctrl

    def _apply_footnotes(self, el) -> None:
        """'…[^각주 내용]' 표시를 그 자리의 한글 각주로 바꾼다 (글자 조각 사이에 각주 개체)."""
        for t in run_texts(el):
            text = t_text(t)
            if "[^" not in text:
                continue
            run = t.getparent()
            parts = FOOTNOTE_RE.split(text)           # [글, 각주, 글, 각주, 글 …]
            set_t(t, parts[0])
            anchor = t
            for k in range(1, len(parts), 2):
                ctrl = self._footnote_ctrl(parts[k].strip())
                anchor.addnext(ctrl)
                anchor = ctrl
                if parts[k + 1]:
                    nt = run.makeelement(f"{{{HP}}}t", {})
                    nt.text = parts[k + 1]
                    anchor.addnext(nt)
                    anchor = nt

    def _apply_emphasis(self, el, role: str) -> None:
        """'**핵심어**' 표시를 그 직원의 강조 글자모양 run 으로 바꾼다 (없으면 본문 글자를 굵게)."""
        for t in run_texts(el):
            text = t_text(t)
            if "**" not in text:
                continue
            run = t.getparent()
            base_id = run.get("charPrIDRef", "0")
            emph_id = self.emph_chars.get(role) or next(iter(self.emph_chars.values()), None) \
                or self._derive_bold(base_id)
            parts = re.split(r"(\*\*[^*]+\*\*)", text)
            new_runs = []
            for part in parts:
                if not part:
                    continue
                emph = part.startswith("**") and part.endswith("**") and len(part) > 4
                r = run.makeelement(f"{{{HP}}}run", {"charPrIDRef": emph_id if emph else base_id})
                tt = r.makeelement(f"{{{HP}}}t", {})
                tt.text = part[2:-2] if emph else part.replace("**", "")
                r.append(tt)
                new_runs.append(r)
            # 원래 run 안에 이 글자 요소만 있으면 run 째로 바꾸고, 아니면 글자 요소만 비운 뒤 뒤에 붙인다
            others = [c for c in run if c is not t]
            if not others:
                for r in reversed(new_runs):
                    run.addnext(r)
                run.getparent().remove(run)
            else:
                set_t(t, "")
                for r in reversed(new_runs):
                    run.addnext(r)

    def _text_para_plain(self, para: az.Para, prefix_key: str | None, content: str, counter: int = 1):
        el = self._clone(para)
        old_len = para.marker[2] if para.marker else 0
        if prefix_key is None:
            new_prefix = ""
        else:
            lead, sep = _marker_parts(para.text) if para.marker else ("", "")
            mark = number_marker(prefix_key, counter)
            new_prefix = (lead + mark + (sep or " ")) if mark else ""
        body_char = None
        if para.emph:          # 원본이 굵은 핵심어로 시작하면 새 내용은 '보통 글자' 조각의 모양으로
            lens = {}
            for run in (r for r in el if local(r) == "run"):
                cid = run.get("charPrIDRef")
                if cid != para.emph[0]:
                    lens[cid] = lens.get(cid, 0) + sum(len(t_text(t).strip()) for t in run if local(t) == "t")
            body_char = max(lens, key=lens.get) if lens else None
        fill_paragraph(el, old_len, new_prefix, content)
        if body_char:
            for t in run_texts(el):
                txt = t_text(t)
                if txt and txt.strip() and (not new_prefix or txt.strip() != new_prefix.strip()) and \
                        content.replace("**", "")[:4] in txt.replace("**", ""):
                    t.getparent().set("charPrIDRef", body_char)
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

    def make_label(self, name: str, content: str):
        """공문 라벨 줄(수신·제목·붙임): '제목  ' 앞부분은 원본 글자모양 그대로, 내용만 바꾼다."""
        proto = self.label_protos.get(name) or next(iter(self.label_protos.values()), None)
        if proto is None:
            return self.make_body(f"{name}  {content}")
        el = self._clone(proto)
        m = az.LABEL_RE.match(proto.text)
        prefix = proto.text[:m.end()] if m and az.label_name(proto.text) == name else f"{name}  "
        fill_paragraph(el, m.end() if m else 0, prefix, content)
        return el

    def make_literal(self, role: str):
        """기관명·발신명의처럼 원본 글을 그대로 두는 줄."""
        proto = self._proto(role)
        return self._clone(proto) if proto is not None else None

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

    # ------------------------------------------------------------ 표
    def _cell_map(self, tr) -> dict[int, object]:
        """원본 행의 칸을 열 번호(colAddr)로 찾을 수 있게 한다 (병합으로 빠진 칸 대비)."""
        out = {}
        for i, tc in enumerate(c for c in tr if local(c) == "tc"):
            addr = next((e for e in tc if local(e) == "cellAddr"), None)
            out[int(addr.get("colAddr", i)) if addr is not None else i] = tc
        return out

    @staticmethod
    def _pick(cells: dict, ci: int, ncol: int):
        """새 표의 ci 열에 쓸 원본 칸: 첫 열은 첫 열, 마지막 열은 마지막 열, 나머지는 가운데 열."""
        cols = sorted(cells)
        if ci == 0 or len(cols) == 1:
            return cells[cols[0]]
        if ci == ncol - 1:
            return cells[cols[-1]]
        return cells[cols[min(ci, len(cols) - 2)] if len(cols) > 2 else cols[-1]]

    def make_table(self, rows: list[list[str]], caption: str = "", header: bool = True):
        """직원 원본 표의 칸 모양(머리행·첫 열·본문·합계 행)을 열 위치별로 본떠 새 표를 만든다.

        - 열 너비: 내용 길이(한글 2, 영숫자 1)에 비례
        - 숫자 칸(420건, 35억 원, +3.2%)은 오른쪽 정렬
        - 첫 열에서 연달아 같은 값은 세로로 병합
        - '합계·소계·계' 행은 원본 합계 행 모양, 없으면 굵게(+밝은 머리행 바탕)
        - caption(예: (단위: 억 원))은 표 위 오른쪽 정렬 줄
        """
        rows = [[str(c).strip() for c in r] for r in rows if r] or [[""]]
        ncol = max(len(r) for r in rows)
        rows = [r + [""] * (ncol - len(r)) for r in rows]
        proto = self._table_proto(rows)
        if proto is not None:
            el = self._clone(proto)
            label_col = bool(proto.table.get("label_col"))
        else:                                   # 직원 문서에 표가 하나도 없으면 기본 표를 직원 글꼴로 만든다
            el = self._basic_table_para(ncol)
            label_col = False
        for t in run_texts(el):
            set_t(t, "")
        tbl = tables_in(el)[0]
        tbl_rows_before = [tr for tr in tbl if local(tr) == "tr"]
        src_rows = [self._cell_map(tr) for tr in tbl if local(tr) == "tr"]
        src_rows = [r for r in src_rows if r] or [{}]
        head_src = src_rows[0]
        total_src = next((r for r in src_rows[1:] if TOTAL_RE.match(cell_text(r[min(r)]))), None)
        body_src = next((r for r in src_rows[1:] if r is not total_src), None) or head_src
        if label_col:
            # 항목|내용 표를 본뜰 때: 라벨 칸 모양 = 머리행·첫 열, 내용 칸 모양 = 나머지
            lab, val = head_src[min(head_src)], head_src[max(head_src)]
            head_src, body_src, total_src = {0: lab, 1: lab}, {0: lab, 1: val}, None

        sz = tbl.find(f"{{{HP}}}sz")
        total_w = int(sz.get("width", "40000")) if sz is not None else 40000
        widths = column_widths(rows, total_w)
        # 내용이 거의 빈 표(템플릿)는 원본 표의 열 비율을 그대로 쓴다
        src_w = self._source_widths(tbl_rows_before)
        if len(src_w) == ncol and sum(1 for r in rows[1:] for c in r[1:] if c) == 0:
            widths = [int(total_w * w / sum(src_w)) for w in src_w]
            widths[-1] = total_w - sum(widths[:-1])

        # 첫 열 세로 병합 범위
        span = [1] * len(rows)
        covered = [False] * len(rows)
        ri = 1 if header else 0
        while ri < len(rows):
            j = ri + 1
            while (j < len(rows) and ncol > 1 and rows[ri][0] and rows[j][0] == rows[ri][0]
                   and not TOTAL_RE.match(rows[ri][0])):
                j += 1
            span[ri] = j - ri
            for k in range(ri + 1, j):
                covered[k] = True
            ri = j

        # 긴 설명이 있는 열은 열 전체를 왼쪽 정렬 (칸마다 정렬이 달라지지 않게)
        long_cols = {ci for ci in range(ncol)
                     if any(_visual_len(r[ci]) > LONG_CELL for r in rows[1:]) and
                     not all(NUM_RE.match(r[ci]) or not r[ci] for r in rows[1:])}
        # 합계 행: 첫 칸 뒤의 빈 칸은 가로로 합친다 (합계 | 빈칸 | 388건 → [합계 2칸] | 388건)
        col_span = [1] * len(rows)
        for ri, row in enumerate(rows):
            if ri and TOTAL_RE.match(row[0]):
                k = 1
                while k < ncol - 1 and not row[k]:
                    k += 1
                col_span[ri] = k

        anchor = None
        for tr in [tr for tr in tbl if local(tr) == "tr"]:
            anchor = anchor if anchor is not None else tr.getprevious()
            tbl.remove(tr)
        heights = []
        new_trs = []
        for ri, row in enumerate(rows):
            is_head = ri == 0 and header
            is_total = not is_head and bool(TOTAL_RE.match(row[0]))
            src = head_src if is_head else (total_src if is_total and total_src else body_src)
            tr = tbl.makeelement(f"{{{HP}}}tr", {})
            row_h = 0
            for ci, value in enumerate(row):
                if ci == 0 and covered[ri]:
                    continue
                if 0 < ci < col_span[ri]:
                    continue
                tc = copy.deepcopy(self._pick(src, ci, ncol))
                tc.set("header", "1" if is_head else "0")
                h = 0
                for e in tc:
                    name = local(e)
                    if name == "cellAddr":
                        e.set("colAddr", str(ci))
                        e.set("rowAddr", str(ri))
                    elif name == "cellSpan":
                        e.set("colSpan", str(col_span[ri] if ci == 0 else 1))
                        e.set("rowSpan", str(span[ri] if ci == 0 else 1))
                    elif name == "cellSz":
                        e.set("width", str(sum(widths[ci:ci + col_span[ri]]) if ci == 0 else widths[ci]))
                        h = int(e.get("height", "1800"))
                        e.set("height", str(h))
                row_h = max(row_h, h)
                ps = cell_paragraphs(tc)
                for extra in ps[1:]:
                    extra.getparent().remove(extra)
                if ps:
                    p = ps[0]
                    fill_paragraph(p, 0, "", value)
                    if not is_head and ci > 0 and NUM_RE.match(value):
                        p.set("paraPrIDRef", self._derive_para(p.get("paraPrIDRef", "0"), "RIGHT"))
                    elif not is_head and ci in long_cols and not is_total:      # 긴 설명 열은 왼쪽 정렬
                        p.set("paraPrIDRef", self._derive_para(p.get("paraPrIDRef", "0"), "LEFT"))
                    if is_total and total_src is None:
                        for run in (r for r in p if local(r) == "run"):
                            run.set("charPrIDRef", self._derive_bold(run.get("charPrIDRef", "0")))
                        light = self._light_fill_id(head_src)
                        if light:
                            tc.set("borderFillIDRef", light)
                tr.append(tc)
            heights.append(row_h or 1800)
            new_trs.append(tr)
        # 병합 칸 높이 = 묶인 행 높이 합
        for ri, tr in enumerate(new_trs):
            if span[ri] > 1:
                first = next(c for c in tr if local(c) == "tc")
                csz = next(e for e in first if local(e) == "cellSz")
                csz.set("height", str(sum(heights[ri:ri + span[ri]])))
        for tr in reversed(new_trs):
            if anchor is not None:
                anchor.addnext(tr)
            else:
                tbl.insert(0, tr)
        tbl.set("rowCnt", str(len(rows)))
        tbl.set("colCnt", str(ncol))
        self._tbl_id += 1
        tbl.set("id", str(self._tbl_id))
        if sz is not None:
            sz.set("width", str(sum(widths)))
            sz.set("height", str(sum(heights)))
        if caption.strip():
            unit = self._proto("unit")
            cap = (self._text_para(unit, None, caption.strip()) if unit is not None
                   else self.make_caption(caption.strip(), self._pick(body_src, 1, ncol)))
            return [cap, el]
        return el

    @staticmethod
    def _source_widths(trs) -> list[int]:
        """원본 표에서 병합 없는 첫 행의 열 너비."""
        for tr in trs:
            cells = [c for c in tr if local(c) == "tc"]
            spans = [next((e for e in c if local(e) == "cellSpan"), None) for c in cells]
            if all(sp is None or sp.get("colSpan", "1") == "1" for sp in spans):
                return [int(next((e for e in c if local(e) == "cellSz"), {}).get("width", "0") or 0) for c in cells]
        return []

    def _basic_table_para(self, ncol: int, *, nrow: int = 2, border: str = "SOLID", head_fill: str | None = "#F2F2F2",
                          width: int | None = None, height: int = 1800, bold_head: bool = True):
        """표 원본이 없을 때: 가는 실선 + 연회색 머리행 표. 글자는 직원 본문 글꼴(머리행 굵게).
        그림 자리 상자(점선 한 칸)도 이 함수로 만든다."""
        fills = self.header.find(f".//{{{HH}}}borderFills")
        base = fills[0]
        ids = []
        for color in (None, head_fill):
            b = copy.deepcopy(base)
            nid = str(max(int(x.get("id", "0")) for x in fills) + 1)
            b.set("id", nid)
            for side in ("leftBorder", "rightBorder", "topBorder", "bottomBorder"):
                e = b.find(f"{{{HH}}}{side}")
                if e is not None:
                    e.set("type", border)
                    e.set("width", "0.12 mm")
                    e.set("color", "#000000")
            d = b.find(f"{{{HH}}}diagonal")
            if d is not None:
                d.set("type", "NONE")
            for old in list(b):
                if local(old) == "fillBrush":
                    b.remove(old)
            if color:
                fb = b.makeelement(f"{{{HC}}}fillBrush", {})
                fb.append(fb.makeelement(f"{{{HC}}}winBrush", {"faceColor": color, "hatchColor": "#999999", "alpha": "0"}))
                b.append(fb)
            fills.append(b)
            ids.append(nid)
        fills.set("itemCnt", str(len(fills)))
        body_id, head_id = ids
        proto = self._proto("body") or (self._proto(f"L{self.depth}") if self.depth else None) \
            or next(p for p in self.doc.paragraphs if p.kind == "p")
        cell_p = self._clone(proto)
        for t in run_texts(cell_p):
            set_t(t, "")
        cell_p.set("paraPrIDRef", self._derive_para(cell_p.get("paraPrIDRef", "0"), "CENTER", indent=False))
        head_p = copy.deepcopy(cell_p)
        if bold_head:
            for run in (r for r in head_p if local(r) == "run"):
                run.set("charPrIDRef", self._derive_bold(run.get("charPrIDRef", "0")))
        pg = next(self.sec.iter(f"{{{HP}}}pagePr"), None)
        mg = pg.find(f"{{{HP}}}margin") if pg is not None else None
        text_w = (int(pg.get("width", "59528")) - int(mg.get("left", "8504")) - int(mg.get("right", "8504")) - 600
                  if pg is not None and mg is not None else 42000)
        width = min(width or text_w, text_w)
        cw = width // ncol
        P = lambda tag, **a: f"<hp:{tag} " + " ".join(f'{k}="{v}"' for k, v in a.items()) + "/>"
        def cell(ci, ri, bid):
            return (f'<hp:tc name="" header="{1 if ri == 0 else 0}" hasMargin="0" protect="0" editable="0" dirty="0" '
                    f'borderFillIDRef="{bid}"><hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" '
                    f'vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" '
                    f'hasTextRef="0" hasNumRef="0"><hp:p/></hp:subList>'
                    + P("cellAddr", colAddr=ci, rowAddr=ri) + P("cellSpan", colSpan=1, rowSpan=1)
                    + P("cellSz", width=cw, height=height)
                    + P("cellMargin", left=510, right=510, top=141, bottom=141) + "</hp:tc>")
        xml = (f'<hp:p xmlns:hp="{HP}" id="0" paraPrIDRef="{cell_p.get("paraPrIDRef")}" styleIDRef="0" pageBreak="0" '
               f'columnBreak="0" merged="0"><hp:run charPrIDRef="0"><hp:tbl id="1" zOrder="0" numberingType="TABLE" '
               f'textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" '
               f'repeatHeader="1" rowCnt="{nrow}" colCnt="{ncol}" cellSpacing="0" borderFillIDRef="{body_id}" noAdjust="0">'
               + P("sz", width=cw * ncol, widthRelTo="ABSOLUTE", height=height * nrow, heightRelTo="ABSOLUTE", protect=0)
               + P("pos", treatAsChar=1, affectLSpacing=0, flowWithText=1, allowOverlap=0, holdAnchorAndSO=0,
                   vertRelTo="PARA", horzRelTo="COLUMN", vertAlign="TOP", horzAlign="LEFT", vertOffset=0, horzOffset=0)
               + P("outMargin", left=283, right=283, top=283, bottom=283)
               + P("inMargin", left=510, right=510, top=141, bottom=141)
               + "".join("<hp:tr>" + "".join(cell(c, r, head_id if r == 0 else body_id) for c in range(ncol)) + "</hp:tr>"
                         for r in range(nrow))
               + "</hp:tbl><hp:t/></hp:run></hp:p>")
        el = parse_xml(xml.encode())
        for tc in el.iter(f"{{{HP}}}tc"):
            sub = next(e for e in tc if local(e) == "subList")
            sub.remove(sub[0])
            sub.append(copy.deepcopy(head_p if tc.get("header") == "1" else cell_p))
        return el

    def make_figure(self, text: str, size: tuple = ()):
        """그림·도식 자리: 원본 그림 크기의 점선 상자 (본문 폭·쪽 높이 70% 안으로)."""
        pg = next(self.sec.iter(f"{{{HP}}}pagePr"), None)
        page_h = int(pg.get("height", "84186")) if pg is not None else 84186
        w, h = (size + (0, 0))[:2] if size else (0, 0)
        w = w or 34000
        h = min(max(h or 17000, 5000), int(page_h * 0.7))
        el = self._basic_table_para(1, nrow=1, border="DASH", head_fill=None, width=w, height=h, bold_head=False)
        p = cell_paragraphs(next(iter_cells(tables_in(el)[0])))[0]
        fill_paragraph(p, 0, "", text if text.startswith("[") else f"[그림] {text}")
        self._tbl_id += 1
        tables_in(el)[0].set("id", str(self._tbl_id))
        return el

    def make_fig_caption(self, text: str, n: int):
        """'<그림 1> 제목' 줄 — 원본 설명 줄의 괄호·글자모양을 따르고 번호만 새로 매긴다."""
        proto = self._proto("caption")
        if proto is None:
            el = self.make_body(f"<그림 {n}> {text}")
            el.set("paraPrIDRef", self._derive_para(el.get("paraPrIDRef", "0"), "CENTER", indent=False))
            return el
        m = az.CAPTION_RE.match(proto.text)
        el = self._clone(proto)
        prefix = f"{m.group(1)}{n}{m.group(3)} " if m else f"<그림 {n}> "
        fill_paragraph(el, m.end() if m else 0, prefix, text)
        return el

    def make_caption(self, text: str, cell=None):
        """표 위 단위·출처 줄 — 그 표 본문 칸의 글자 서식으로, 오른쪽 정렬."""
        src = cell_paragraphs(cell)[0] if cell is not None and cell_paragraphs(cell) else None
        if src is not None:
            el = copy.deepcopy(src)
            _sanitize(el)
            fill_paragraph(el, 0, "", text)
        else:
            proto = self._proto("body") or self._proto("note") or next(p for p in self.doc.paragraphs if p.kind == "p")
            el = self._text_para(proto, None, text)
        el.set("paraPrIDRef", self._derive_para(el.get("paraPrIDRef", "0"), "RIGHT", indent=False))
        return el

    # ------------------------------------------------------------ 파생 서식 (header.xml 에 새 모양 추가)
    def _derive_para(self, pid: str, align: str, indent: bool = True) -> str:
        key = ("p", pid, align, indent)
        if key in self._derived:
            return self._derived[key]
        props = self.header.find(f".//{{{HH}}}paraProperties")
        src = next((p for p in props if p.get("id") == pid), None)
        if src is None:
            return pid
        al = src.find(f"{{{HH}}}align")
        if al is not None and al.get("horizontal") == align and indent:
            self._derived[key] = pid
            return pid
        new = copy.deepcopy(src)
        nid = str(max(int(p.get("id", "0")) for p in props) + 1)
        new.set("id", nid)
        if new.find(f"{{{HH}}}align") is not None:
            new.find(f"{{{HH}}}align").set("horizontal", align)
        if not indent:
            for mg in new.iter(f"{{{HH}}}margin"):
                for c in mg:
                    if local(c) in ("left", "intent"):
                        c.set("value", "0")
        props.append(new)
        props.set("itemCnt", str(len(props)))
        self._derived[key] = nid
        return nid

    def _derive_bold(self, cid: str) -> str:
        key = ("c", cid)
        if key in self._derived:
            return self._derived[key]
        props = self.header.find(f".//{{{HH}}}charProperties")
        src = next((c for c in props if c.get("id") == cid), None)
        if src is None or src.find(f"{{{HH}}}bold") is not None:
            return cid
        new = copy.deepcopy(src)
        nid = str(max(int(c.get("id", "0")) for c in props) + 1)
        new.set("id", nid)
        bold = new.makeelement(f"{{{HH}}}bold", {})
        anchor = next((c for c in new if local(c) in ("underline", "strikeout", "outline", "shadow")), None)
        if anchor is not None:
            anchor.addprevious(bold)
        else:
            new.append(bold)
        props.append(new)
        props.set("itemCnt", str(len(props)))
        self._derived[key] = nid
        return nid

    def _light_fill_id(self, head_cells: dict) -> str | None:
        """머리행 바탕색이 밝으면 그 테두리/바탕 id (합계 행 강조용)."""
        if not head_cells:
            return None
        bid = head_cells[min(head_cells)].get("borderFillIDRef")
        for b in self.header.iter(f"{{{HH}}}borderFill"):
            if b.get("id") == bid:
                wb = next(b.iter(f"{{{HC}}}winBrush"), None)
                color = (wb.get("faceColor") if wb is not None else "") or ""
                if re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
                    r, g, b_ = (int(color[i:i + 2], 16) for i in (1, 3, 5))
                    if 0.299 * r + 0.587 * g + 0.114 * b_ > 180:
                        return bid
        return None

    def _with_page_habit(self, blocks: list[Block]) -> list[Block]:
        """쪽 나눔이 지정되지 않은 초안에, 이 직원의 '대제목마다 새 쪽' 습관을 적용한다."""
        if any(b.page_break for b in blocks) or self.doc.page_breaks.get("L1", 0) < 0.5:
            return blocks
        out, seen_l1 = [], False
        for b in blocks:
            if b.kind == "item" and b.level == 1:
                if seen_l1:
                    b = Block(b.kind, b.text, b.level, b.rows, b.header, b.name, page_break=True, size=b.size)
                seen_l1 = True
            out.append(b)
        return out

    # ------------------------------------------------------------ 조립
    def has_lead_banner(self) -> bool:
        """첫 문단이 기관 머리 표(보도자료 띠·로고 줄 등)인가."""
        return bool(self.doc.paragraphs) and self.doc.paragraphs[0].role == "table"

    def _lead_banner(self):
        """첫 문단의 머리 표를 구역 정의와 함께 그대로 둔다. 긴 칸 글(내용)은 지운다."""
        el = copy.deepcopy(self.top[0])
        for e in list(el.iter(f"{{{HP}}}linesegarray")):
            e.getparent().remove(e)
        for t in run_texts(el):
            set_t(t, "")
        for tbl in tables_in(el):
            for tc in iter_cells(tbl):
                for p in cell_paragraphs(tc):
                    text = "".join(t_text(t) for t in run_texts(p)).strip()
                    if len(text) > 15:
                        fill_paragraph(p, 0, "", "")
        return el

    def _section_runs(self, include_first: bool = True):
        """구역 정의(secPr)·단 설정·머리말/꼬리말·쪽 번호 같은 조판 부호는 그대로 가져간다."""
        runs = []
        first = self.top[0] if include_first else []
        for run in first:
            if local(run) == "run" and any(local(c) in ("secPr", "ctrl") for c in run):
                r = copy.deepcopy(run)
                for c in list(r):     # 구역 정의와 조판 부호만 남긴다 (같은 run 의 표·그림·글은 뺀다)
                    if local(c) == "secPr":
                        continue
                    if local(c) == "ctrl" and any(local(x) in KEEP_SECTION_CTRL for x in c):
                        continue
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
        fig_no = 0
        blocks = self._with_page_habit(blocks)
        for bi, b in enumerate(blocks):
            if b.kind in ("title", "meta", "label", "table"):
                b = Block(b.kind, strip_emph(b.text), b.level, [[strip_emph(c) for c in r] for r in b.rows],
                          b.header, b.name, b.page_break, b.size)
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
                el = self.make_table(b.rows, b.text, header=b.header)
            elif b.kind == "empty":
                el = self.make_empty()
            elif b.kind == "label":
                el = self.make_label(b.name, b.text)
            elif b.kind in ("org", "sign"):
                el = self.make_literal(b.kind)
            elif b.kind == "figure":
                el = self.make_figure(b.text, b.size)
                nxt = blocks[bi + 1] if bi + 1 < len(blocks) else None
                if not b.text.startswith("[") and self._proto("caption") is not None and \
                        not (nxt is not None and nxt.kind == "caption"):
                    fig_no += 1          # AI 초안의 그림: 이 직원이 그림 설명 줄을 다는 습관이면 붙인다
                    el = [el, self.make_fig_caption(b.text.split(":")[0].strip(), fig_no)]
            elif b.kind == "caption":
                fig_no += 1
                el = self.make_fig_caption(b.text, fig_no)
            else:
                el = self.make_body(b.text)
            if el is None:
                continue
            els = el if isinstance(el, list) else [el]
            if b.page_break and paras:
                els[0].set("pageBreak", "1")
            paras.extend(els)
        if not paras:
            paras = [self.make_body("")]

        if self.has_lead_banner():
            # 머리 표 문단이 구역 정의를 그대로 품고 맨 앞에 선다. 뒤 문단의 머리말/꼬리말만 옮겨 붙인다.
            banner = self._lead_banner()
            for r in self._section_runs(include_first=False):
                banner.append(r)
            paras.insert(0, banner)
        else:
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
        # 기준 구역 하나만 남긴다
        for other in [sp for sp in self.pkg.section_paths() if sp != self.sec_path]:
            files.pop(other, None)
            for it in list(manifest):
                if it.get("href") == other:
                    for ref in list(spine):
                        if ref.get("idref") == it.get("id"):
                            spine.remove(ref)
                    manifest.remove(it)
        # 한글은 구역을 section0 부터 찾는다 → 남긴 구역이 다른 번호면 section0 으로 바꾼다
        main = "Contents/section0.xml"
        if self.sec_path != main:
            files[main] = files.pop(self.sec_path)
            for it in manifest:
                if it.get("href") == self.sec_path:
                    old_id = it.get("id")
                    it.set("href", main)
                    it.set("id", "section0")
                    for ref in spine:
                        if ref.get("idref") == old_id:
                            ref.set("idref", "section0")
        header = to_bytes(self.header)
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

        # 미리보기 글: 한글처럼 본문 XML 순서 그대로 (표 안 글 포함)
        lines, cur = [], None
        for t in sec.iter(f"{{{HP}}}t"):                    # XML 에 글자가 나오는 순서 그대로 (머리말 포함)
            par = t.getparent().getparent()
            if par is not cur:
                lines.append("")
                cur = par
            lines[-1] += t_text(t)
        text = "\r\n".join(x.strip() for x in lines if x.strip())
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


MAX_PER_SECTION = 8     # 대제목 하나 아래에 남길 블록 수
MAX_BLOCKS = 70         # 템플릿 전체 블록 수
MAX_TABLES = 4


def _template_table(p: az.Para) -> list[list[str]]:
    src = (p.table or {}).get("texts") or [[""]]
    if (p.table or {}).get("label_col"):                 # 항목|내용 표: 항목은 남기고 내용만 비운다
        return [[r[0] if len(r[0]) <= 15 else "[항목]"] + ["" for _ in r[1:]] for r in src]
    if len(src) == 1 and len(src[0]) == 1:           # 한 칸 상자: 장 제목 띠·강조 상자
        t = src[0][0]
        return [[t if 0 < len(t) <= 15 else ("[장 제목]" if len(t) <= 40 else "[강조 내용]")]]
    head = [c if len(c) <= 15 else "[소제목]" if len(src) == 1 else "" for c in src[0]]
    if len(src) == 1:                                  # 한 줄짜리 번호 상자 등
        return [head]
    return [head] + [["" for _ in head] for _ in range(min(len(src) - 1, 3))]


def template_blocks(doc: az.DocProfile, keep_headings: bool = True, title: str | None = None) -> list[Block]:
    """대표 문서의 흐름을 그대로 따라가며 내용만 자리표시로 바꾼 뼈대를 만든다.

    같은 역할이 연달아 3번 이상, 대제목 하나 아래 8블록 초과, 전체 70블록 초과는 줄인다.
    """
    blocks: list[Block] = []
    prev_role, run_len, in_section, tables = None, 0, 0, 0
    caption = ""
    LABEL_FILL = {"수신": "[수신처]", "경유": "[경유]", "참조": "[참조]", "발신": "[발신]",
                  "붙임": "[붙임 문서명] 1부.  끝.", "제목": title or "[문서 제목]"}
    for p in doc.paragraphs:
        role = p.role
        before = len(blocks)
        if len(blocks) >= MAX_BLOCKS:
            break
        if role == prev_role and role != "L1":
            run_len += 1
            if run_len >= 2:
                continue
        else:
            prev_role, run_len = role, 0
        if role == "L1":
            in_section = 0
        elif role not in ("title", "meta"):
            in_section += 1
            if in_section > MAX_PER_SECTION:
                continue
        if p.index == 0 and role in ("empty", "table"):    # 첫 머리 표는 Composer 가 그대로 둔다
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
                lv = doc.levels[lvl - 1] if lvl - 1 < len(doc.levels) else {}
                if lv.get("emphasis", 0) >= 0.4 and lv.get("emph_lead", 0) >= 0.5:
                    text = "**[핵심어]** " + text
            if p.footnotes:
                text += "[^(각주 내용)]"
            blocks.append(Block("item", text, level=lvl))
        elif role == "note":
            blocks.append(Block("note", "[참고 사항]"))
        elif role == "unit":
            caption = "(단위: [단위])"
        elif role == "label":
            name = az.label_name(p.text)
            blocks.append(Block("label", LABEL_FILL.get(name, "[내용]"), name=name))
        elif role in ("org", "sign"):
            blocks.append(Block(role))
        elif role == "figure":
            fig = p.figure or {}
            mm = lambda v: round(v / 283.46)
            blocks.append(Block("figure", f"[그림·도표 자리 — 원본 {mm(fig.get('w', 0))}×{mm(fig.get('h', 0))}mm]",
                                size=(fig.get("w", 0), fig.get("h", 0))))
        elif role == "caption":
            blocks.append(Block("caption", "[그림 제목]"))
        elif role == "table":
            if tables >= MAX_TABLES:
                continue
            tables += 1
            blocks.append(Block("table", caption, rows=_template_table(p),
                                header=not (p.table or {}).get("label_col")))
            caption = ""
        elif role == "empty":
            if blocks and blocks[-1].kind != "empty":
                blocks.append(Block("empty"))
        else:
            blocks.append(Block("body", "[본문 내용]"))
        if p.page_break and len(blocks) > before:       # 원본에서 새 쪽으로 시작한 자리
            blocks[before].page_break = True
    if not any(b.kind == "title" or (b.kind == "label" and b.name == "제목") for b in blocks):
        blocks.insert(0, Block("title", title or "[문서 제목]"))
    return blocks


def frame_blocks(doc: az.DocProfile, blocks: list[Block]) -> list[Block]:
    """초안을 기준 문서의 고정 틀(기관명·수신·제목 줄·붙임·발신명의)에 끼운다."""
    roles = [p.role for p in doc.paragraphs]
    if not any(r in ("org", "label", "sign") for r in roles):
        return blocks
    title = next((b.text for b in blocks if b.kind == "title"), "")
    tmpl = template_blocks(doc, keep_headings=False, title=title)
    head, tail, seen_body = [], [], False
    for b in tmpl:
        if b.kind in ("item", "body", "note", "table"):
            seen_body = True
            continue
        if b.kind in ("org", "label", "sign"):
            (tail if seen_body else head).append(b)
    has_subject = any(b.kind == "label" and b.name == "제목" for b in head)
    body = [b for b in blocks if not (has_subject and b.kind == "title")]
    return head + body + tail


def write(path: str | Path, data: bytes) -> Path:
    path = Path(path)
    path.write_bytes(data)
    return path
