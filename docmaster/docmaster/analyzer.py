"""HWPX 문서의 서식·구조·문체를 분석하고, 직원 단위 대표 서식을 뽑는다."""
from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .hwpxio import (HC, HH, HP, HWPUNIT_PER_MM, HwpxPackage, cell_paragraphs, cell_text, iter_cells,
                     local, para_text, parse_xml, run_texts, t_text, tables_in)

# ---------------------------------------------------------------- 머리 기호
_KOR = "가나다라마바사아자차카타파하"
PATTERN_MARKERS = [
    ("Ⅰ.", r"[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]\s*\.?(?=\s)"),
    ("I.", r"(?:I|II|III|IV|V|VI|VII|VIII|IX|X)\.(?=\s)"),
    ("(1)", r"\(\d{1,2}\)"),
    ("1)", r"\d{1,2}\)"),
    ("1.", r"\d{1,2}\.(?=\s)"),
    ("(가)", rf"\([{_KOR}]\)"),
    ("가)", rf"[{_KOR}]\)"),
    ("가.", rf"[{_KOR}]\.(?=\s)"),
    ("①", r"[①-⑳]"),
    ("❶", r"[❶-❿➊-➓]"),
]
# ㅇ(한글 자모)·￭ 는 공공기관 보고서에서 ○·■ 대신 흔히 쓰는 기호
SYMBOL_MARKERS = "□■￭▪◾◇◆○●◎ㅇ❍◦∘•·▶▷►▸‣➢➤✓✔-–—※*"
SPACE_REQUIRED = {"ㅇ", "-", "–", "—", "*"}   # 바로 뒤에 띄어쓰기가 있어야 기호로 본다
NOTE_KEYS = {"※", "*"}
_SYMBOL_NORMAL = {"–": "-", "—": "-", "∘": "◦"}

_MARKER_RE = [(k, re.compile(r"^(\s*)(" + p + r")(\s*)")) for k, p in PATTERN_MARKERS]
_SYMBOL_RE = re.compile(r"^(\s*)([" + re.escape(SYMBOL_MARKERS) + r"])(\s*)(?=\S)")


def detect_marker(text: str):
    """(키, 표시용 기호, 접두부 길이) 또는 None."""
    for key, rx in _MARKER_RE:
        m = rx.match(text)
        if m:
            return key, key, m.end()
    m = _SYMBOL_RE.match(text)
    if m and not (m.group(2) in SPACE_REQUIRED and not m.group(3)):
        sym = _SYMBOL_NORMAL.get(m.group(2), m.group(2))
        return sym, sym, m.end()
    return None


# ---------------------------------------------------------------- header.xml
@dataclass
class HeaderInfo:
    fonts: dict[str, str] = field(default_factory=dict)          # 한글 글꼴 id -> 이름
    chars: dict[str, dict] = field(default_factory=dict)
    paras: dict[str, dict] = field(default_factory=dict)
    fills: dict[str, str | None] = field(default_factory=dict)
    bullets: dict[str, str] = field(default_factory=dict)
    styles: dict[str, str] = field(default_factory=dict)

    @classmethod
    def parse(cls, data: bytes) -> "HeaderInfo":
        root = parse_xml(data)
        h = cls()
        for ff in root.iter(f"{{{HH}}}fontface"):
            if ff.get("lang") == "HANGUL":
                for f in ff.iter(f"{{{HH}}}font"):
                    h.fonts[f.get("id")] = f.get("face", "")
        for c in root.iter(f"{{{HH}}}charPr"):
            fr = c.find(f"{{{HH}}}fontRef")
            h.chars[c.get("id")] = {
                "size": int(c.get("height", "1000")) / 100,
                "bold": c.find(f"{{{HH}}}bold") is not None,
                "italic": c.find(f"{{{HH}}}italic") is not None,
                "color": c.get("textColor", "#000000"),
                "font": h.fonts.get(fr.get("hangul") if fr is not None else "0", ""),
            }
        for p in root.iter(f"{{{HH}}}paraPr"):
            al = p.find(f"{{{HH}}}align")
            hd = p.find(f"{{{HH}}}heading")
            mg = next(p.iter(f"{{{HH}}}margin"), None)
            ls = next(p.iter(f"{{{HH}}}lineSpacing"), None)

            def mval(name, mg=mg):
                if mg is None:
                    return 0
                e = mg.find(f"{{{HC}}}{name}")
                return int(e.get("value", "0")) if e is not None else 0

            h.paras[p.get("id")] = {
                "align": al.get("horizontal", "JUSTIFY") if al is not None else "JUSTIFY",
                "left": mval("left"), "intent": mval("intent"), "right": mval("right"),
                "prev": mval("prev"), "next": mval("next"),
                "line_type": ls.get("type", "PERCENT") if ls is not None else "PERCENT",
                "line": int(ls.get("value", "160")) if ls is not None else 160,
                "heading": hd.get("type", "NONE") if hd is not None else "NONE",
                "heading_id": hd.get("idRef", "0") if hd is not None else "0",
                "heading_level": int(hd.get("level", "0")) if hd is not None else 0,
            }
        for b in root.iter(f"{{{HH}}}borderFill"):
            wb = next(b.iter(f"{{{HC}}}winBrush"), None)
            color = wb.get("faceColor") if wb is not None else None
            h.fills[b.get("id")] = None if color in (None, "none", "#FFFFFF", "#ffffff") else color
        for b in root.iter(f"{{{HH}}}bullet"):
            h.bullets[b.get("id")] = b.get("char", "•")
        for s in root.iter(f"{{{HH}}}style"):
            h.styles[s.get("id")] = s.get("name", "")
        return h


# ---------------------------------------------------------------- 문단 분석
ALIGN_KO = {"JUSTIFY": "양쪽", "LEFT": "왼쪽", "RIGHT": "오른쪽", "CENTER": "가운데",
            "DISTRIBUTE": "배분", "DISTRIBUTE_SPACE": "나눔"}


def _dominant_char(p, header: HeaderInfo) -> dict:
    best, best_len = None, -1
    for run in p:
        if local(run) != "run":
            continue
        n = sum(len(t_text(c)) for c in run if local(c) == "t")
        if n > best_len:
            best, best_len = run.get("charPrIDRef"), n
    return header.chars.get(best or "0", {"size": 10, "bold": False, "color": "#000000", "font": "", "italic": False})


@dataclass
class Para:
    index: int
    kind: str              # "p" | "table" | "empty"
    text: str
    char: dict
    para: dict
    marker: tuple | None = None   # (key, label, prefix_len)
    indent_pt: float = 0.0
    role: str = "body"     # title | meta | L1.. | note | body | table | empty
    table: dict | None = None
    emph: tuple | None = None     # (강조 글자모양 id, 강조된 글, 내용 맨 앞인가)
    page_break: bool = False      # 이 문단부터 새 쪽
    figure: dict | None = None    # 그림·도형 문단: {"kind", "w", "h"} (HWPUNIT)
    footnotes: list = field(default_factory=list)   # 문단에 달린 각주 내용

    @property
    def content(self) -> str:
        return self.text[self.marker[2]:].strip() if self.marker else self.text.strip()


def _table_info(tbl, header: HeaderInfo) -> dict:
    rows = [r for r in tbl if local(r) == "tr"]
    cells = list(iter_cells(tbl))
    first_row = [c for c in rows[0] if local(c) == "tc"] if rows else []
    head_fill = next((header.fills.get(c.get("borderFillIDRef")) for c in first_row
                      if header.fills.get(c.get("borderFillIDRef"))), None)
    head_char = None
    if first_row:
        ps = cell_paragraphs(first_row[0])
        if ps:
            head_char = _dominant_char(ps[0], header)
    # 항목|내용 표: 머리행 없이 모든 행의 첫 칸만 음영
    label_col = False
    if len(rows) >= 2:
        pairs = []
        for r in rows:
            tcs = [c for c in r if local(c) == "tc"]
            if len(tcs) >= 2:
                pairs.append((header.fills.get(tcs[0].get("borderFillIDRef")),
                              header.fills.get(tcs[-1].get("borderFillIDRef"))))
        label_col = len(pairs) == len(rows) and all(a and a != b for a, b in pairs)
    return {
        "label_col": label_col,
        "rows": int(tbl.get("rowCnt", len(rows) or 1)),
        "cols": int(tbl.get("colCnt", len(first_row) or 1)),
        "cells": len(cells),
        "head_fill": head_fill,
        "head_bold": bool(head_char and head_char["bold"]),
        "cell_size": head_char["size"] if head_char else None,
        "first_text": cell_text(cells[0]) if cells else "",
        "texts": [[cell_text(c) for c in r if local(c) == "tc"] for r in rows],
    }


FIGURE_TAGS = {"pic", "container", "ole", "chart", "rect", "ellipse", "arc", "polygon", "curve", "connectLine",
               "line", "textart", "video"}
CAPTION_RE = re.compile(r"^\s*([<〈\[［(]\s*(?:그림|사진|도표|도식|그래프)\s*)(\d+)(\s*[>〉\]］)])\s*")


def _figure_info(p) -> dict | None:
    for run in p:
        if local(run) != "run":
            continue
        for c in run:
            if local(c) in FIGURE_TAGS:
                sz = next((e for e in c if local(e) == "sz"), None)
                return {"kind": local(c), "w": int(sz.get("width", "0")) if sz is not None else 0,
                        "h": int(sz.get("height", "0")) if sz is not None else 0}
    return None


def analyze_paragraph(i: int, p, header: HeaderInfo) -> Para:
    para = _analyze_paragraph(i, p, header)
    para.page_break = p.get("pageBreak") == "1"
    para.footnotes = [" ".join(para_text(q) for q in fn.iter(f"{{{HP}}}p")).strip()
                      for run in p if local(run) == "run" for c in run if local(c) == "ctrl"
                      for fn in c if local(fn) == "footNote"]
    return para


def _analyze_paragraph(i: int, p, header: HeaderInfo) -> Para:
    tbls = tables_in(p)
    text = para_text(p)
    pp = header.paras.get(p.get("paraPrIDRef", "0"), {"left": 0, "intent": 0, "line": 160, "align": "JUSTIFY",
                                                       "heading": "NONE", "heading_level": 0, "heading_id": "0"})
    if tbls:
        info = _table_info(tbls[0], header)
        ch = _dominant_char(cell_paragraphs(next(iter_cells(tbls[0])))[0], header) \
            if info["cells"] and cell_paragraphs(next(iter_cells(tbls[0]))) else _dominant_char(p, header)
        return Para(i, "table", text, ch, pp, role="table", table=info)
    fig = _figure_info(p)
    if fig is not None and len(text.strip()) <= 20:        # 그림·도형이 주인 문단
        return Para(i, "figure", text, _dominant_char(p, header), pp, role="figure", figure=fig)
    if not text.strip():
        return Para(i, "empty", text, _dominant_char(p, header), pp, role="empty")
    ch = _dominant_char(p, header)
    marker = detect_marker(text)
    if marker is None and pp.get("heading") in ("NUMBER", "OUTLINE", "BULLET"):
        lvl = pp.get("heading_level", 0)
        if pp["heading"] == "BULLET":
            label = header.bullets.get(pp.get("heading_id"), "•")
        else:
            label = f"자동번호{lvl + 1}"
        marker = (f"auto-{pp['heading']}-{lvl}", label, 0)
    lead = len(text) - len(text.lstrip(" 　"))
    spaces = text[:lead].count(" ") * 0.5 + text[:lead].count("　")
    indent = (pp["left"] + max(pp["intent"], 0)) / 100 + spaces * ch["size"]
    return Para(i, "p", text, ch, pp, marker=marker, indent_pt=round(indent, 1),
                emph=_find_emphasis(p, header, ch, marker[2] if marker else 0))


def _find_emphasis(p, header: "HeaderInfo", body_char: dict, prefix_len: int):
    """문단 내용 중 본문 글자와 달리 굵게(또는 다른 색으로) 쓴 부분 — 핵심어 강조 습관."""
    pos, found, content_len, prev_emph = 0, [], 0, False
    for run in p:
        if local(run) != "run":
            continue
        txt = "".join(t_text(t) for t in run if local(t) == "t")
        start, pos = pos, pos + len(txt)
        if pos <= prefix_len or not txt:
            continue
        content_len += len(txt.strip())
        c = header.chars.get(run.get("charPrIDRef"), body_char)
        is_emph = (c["bold"] and not body_char["bold"]) or (
            c["color"] != body_char["color"] and c["bold"] == body_char["bold"] and c["color"] not in ("#000000", "#000"))
        if is_emph and txt.strip():
            if prev_emph and found:                       # 이어진 강조 조각은 하나로
                cid, t0, lead = found[-1]
                found[-1] = (cid, t0 + txt, lead)
            else:
                found.append((run.get("charPrIDRef"), txt, start <= prefix_len + 1))
        prev_emph = is_emph if txt.strip() else prev_emph
    if not found:
        return None
    emph_len = sum(len(t) for _, t, _ in found)
    if emph_len >= content_len * 0.7:          # 문단 대부분이 굵으면 '강조'가 아니라 그 수준의 글자모양
        return None
    cid, text, lead = found[0]
    return cid, text.strip(), lead


# ---------------------------------------------------------------- 문체
def classify_ending(text: str) -> str | None:
    s = re.sub(r"[\s\.\)\]」』\"']+$", "", text)
    if len(s) < 4:
        return None
    if s.endswith("니다"):
        return "~니다(서술)"
    if re.search(r"[가-힣]다$", s):
        return "~다(서술)"
    last = s[-1]
    if last in "함임음됨짐봄옴줌":
        return f"~{last}(개조식)"
    if re.search(r"(예정|필요|요망|계획|추진|검토|완료|실시|확대|강화|개선|제고|마련|기대)$", s):
        return "명사형(개조식)"
    if re.search(r"[가-힣]$", s):
        return "명사형(개조식)"
    return None


# ---------------------------------------------------------------- 문서 프로필
def _mode(values, default=None):
    values = [v for v in values if v not in (None, "")]
    return Counter(values).most_common(1)[0][0] if values else default


def _paper(w: float, h: float) -> str:
    w, h = sorted((w, h))
    for name, (pw, ph) in {"A4": (210, 297), "B5": (182, 257), "A3": (297, 420), "Letter": (216, 279)}.items():
        if abs(w - pw) < 3 and abs(h - ph) < 3:
            return name
    return f"{w:.0f}×{h:.0f}mm"


@dataclass
class DocProfile:
    path: str
    title: str
    creator: str
    page: dict
    body: dict
    title_style: dict | None
    levels: list[dict]
    notes: list[dict]
    tables: dict
    writing: dict
    headings: list[str]
    paragraphs: list[Para]
    stats: dict
    section: str = "Contents/section0.xml"
    page_breaks: dict = field(default_factory=dict)

    @property
    def level_keys(self) -> list[str]:
        return [lv["key"] for lv in self.levels]

    def summary(self) -> dict:
        d = {k: getattr(self, k) for k in ("path", "title", "creator", "page", "body", "title_style", "levels",
                                            "notes", "tables", "writing", "headings", "stats")}
        return d


def _style_entry(paras: list[Para], key: str, label: str) -> dict:
    return {
        "key": key,
        "label": label,
        "count": len(paras),
        "font": _mode(p.char["font"] for p in paras),
        "size": _mode(p.char["size"] for p in paras),
        "bold": _mode(p.char["bold"] for p in paras),
        "color": _mode(p.char["color"] for p in paras),
        "indent_pt": round(statistics.median(p.indent_pt for p in paras), 1),
        "line": _mode(p.para["line"] for p in paras),
        "avg_len": round(statistics.mean(len(p.content) for p in paras)),
        "examples": [p.content for p in paras[:3] if p.content],
        "emphasis": round(sum(1 for p in paras if p.emph) / len(paras), 2),
        "emph_lead": round(sum(1 for p in paras if p.emph and p.emph[2]) / max(1, sum(1 for p in paras if p.emph)), 2),
        "emph_examples": [p.emph[1] for p in paras if p.emph][:3],
    }


_T_RE = re.compile(rb"<hp:t>([^<]*)</hp:t>")
TITLE_SKIP = re.compile(r"^[\d\s.\-/()~:·,]*$|^\d{4}\s*\.\s*\d{1,2}\s*\.?\s*$|^\d{4}년\s*\d{1,2}월")


UNIT_RE = re.compile(r"^\s*[\(（<〈]?\s*단\s*위\s*[:：]")
LABEL_RE = re.compile(r"^\s*(수\s*신|\(?\s*경\s*유\s*\)?|제\s*목|붙\s*임|참\s*조|발\s*신)\s*[:：]?\s+(?=\S)")


def label_name(text: str) -> str:
    m = LABEL_RE.match(text)
    return re.sub(r"[\s()]", "", m.group(1)) if m else ""


def label_content(text: str) -> str:
    m = LABEL_RE.match(text)
    return text[m.end():].strip() if m else text.strip()


def main_section(pkg: HwpxPackage) -> str:
    """글이 가장 많은 구역(본문). 표지·목차가 앞 구역에 따로 있는 문서를 위해."""
    paths = pkg.section_paths()
    if len(paths) == 1:
        return paths[0]
    return max(paths, key=lambda sp: sum(len(m) for m in _T_RE.findall(pkg.files.get(sp, b""))))


def _title_text(p) -> str:
    return (p.table["first_text"] if p.kind == "table" else p.text).strip()


def analyze_document(source: str | Path, pkg: HwpxPackage | None = None) -> DocProfile:
    pkg = pkg or HwpxPackage.open(source)
    header = HeaderInfo.parse(pkg.files["Contents/header.xml"])
    sec_path = main_section(pkg)
    sec = parse_xml(pkg.files[sec_path])
    meta = pkg.metadata()

    top = [p for p in sec if local(p) == "p"]
    paras = [analyze_paragraph(i, p, header) for i, p in enumerate(top)]

    # 쪽 설정
    page_pr = next(sec.iter(f"{{{HP}}}pagePr"), None)
    page = {}
    if page_pr is not None:
        w = int(page_pr.get("width", "59528")) / HWPUNIT_PER_MM
        h = int(page_pr.get("height", "84186")) / HWPUNIT_PER_MM
        m = page_pr.find(f"{{{HP}}}margin")
        margins = {k: round(int(m.get(k, "0")) / HWPUNIT_PER_MM, 1) for k in
                   ("top", "bottom", "left", "right", "header", "footer")} if m is not None else {}
        page = {"paper": _paper(w, h), "landscape": page_pr.get("landscape") == "NARROWLY",
                "width_mm": round(w, 1), "height_mm": round(h, 1), "margins": margins}

    text_paras = [p for p in paras if p.kind == "p"]
    weights = Counter()
    for p in text_paras:
        weights[(p.char["font"], p.char["size"])] += len(p.text)
    body_font, body_size = weights.most_common(1)[0][0] if weights else ("", 10.0)

    # 제목: 앞쪽 내용 블록 중 가장 큰 글자 (한두 칸짜리 표 제목 상자 포함, 날짜·숫자만인 줄은 제외)
    content = [p for p in paras if p.kind != "empty"]
    title_para = None
    cands = []
    for p in content[:6]:
        if len(_title_text(p)) < 4 or TITLE_SKIP.match(_title_text(p)):
            continue
        if p.kind == "p" and not (p.marker and p.marker[0] not in NOTE_KEYS and p.char["size"] <= body_size):
            cands.append(p)
        elif p.kind == "table" and p.table["cells"] <= 2 and p.table["first_text"]:
            cands.append(p)
    if cands:
        best = max(cands, key=lambda p: (p.char["size"], p.char["bold"]))
        if best.char["size"] >= body_size * 1.15 or best.para.get("align") == "CENTER" or \
                (best.kind == "table" and best is cands[0]):
            title_para = best
            best.role = "title"

    # 머리 기호 수준
    groups: dict[str, list[Para]] = {}
    labels: dict[str, str] = {}
    for p in text_paras:
        if p.marker and p.role != "title":
            groups.setdefault(p.marker[0], []).append(p)
            labels[p.marker[0]] = p.marker[1]
    level_keys = [k for k in groups if k not in NOTE_KEYS]
    level_keys.sort(key=lambda k: (statistics.median(p.indent_pt for p in groups[k]), groups[k][0].index))
    for rank, k in enumerate(level_keys):
        for p in groups[k]:
            p.role = f"L{rank + 1}"
    for k in NOTE_KEYS & groups.keys():
        for p in groups[k]:
            p.role = "note"

    # 표 위 단위 줄, 공문 라벨 줄(수신·제목·붙임 …), 끝의 발신명의
    for p in text_paras:
        if p.role == "body" and CAPTION_RE.match(p.text):
            p.role = "caption"
        if p.role == "body" and UNIT_RE.match(p.text):
            p.role = "unit"
        elif p.role in ("body", "meta") and LABEL_RE.match(p.text):
            p.role = "label"
    subject = next((p for p in text_paras if p.role == "label" and label_name(p.text) == "제목"), None)
    if subject is not None and title_para is not None and title_para.kind == "p":
        title_para.role = "org"          # 공문 맨 위 기관명 — 제목은 '제목' 줄에 있다
    last = next((p for p in reversed(content) if p.kind == "p"), None)
    if last is not None and last.role == "body" and last.para.get("align") == "CENTER" and \
            last.char["size"] >= body_size * 1.3:
        last.role = "sign"

    # 작성 정보(날짜·부서) 줄: 제목 바로 뒤, 첫 머리기호 전의 짧은 일반 문단 (표지처럼 제목 앞에 있는 짧은 줄 포함)
    if title_para is not None:
        for p in content[:content.index(title_para)]:
            if p.kind == "p" and p.role == "body" and len(p.text.strip()) <= 40:
                p.role = "meta"
        for p in content[content.index(title_para) + 1:content.index(title_para) + 4]:
            if p.kind == "p" and p.role == "body" and len(p.text.strip()) <= 40:
                p.role = "meta"
            else:
                break

    levels = [_style_entry(groups[k], k, labels[k]) for k in level_keys]
    notes = [_style_entry(groups[k], k, labels[k]) for k in NOTE_KEYS & groups.keys()]
    body_paras = [p for p in text_paras if p.role == "body"]
    body_para = body_paras or [p for p in text_paras if p.role.startswith("L")] or text_paras

    title_style = None
    if title_para is not None:
        title_style = {"font": title_para.char["font"], "size": title_para.char["size"],
                       "bold": title_para.char["bold"], "color": title_para.char["color"],
                       "align": title_para.para.get("align"), "in_table": title_para.kind == "table"}
    title_text = (title_para.table["first_text"] if title_para is not None and title_para.kind == "table"
                  else title_para.text.strip() if title_para is not None else "")
    if subject is not None:
        title_text = label_content(subject.text)
        title_style = {"font": subject.char["font"], "size": subject.char["size"], "bold": subject.char["bold"],
                       "color": subject.char["color"], "align": subject.para.get("align"), "in_table": False}

    tables = [p for p in paras if p.kind == "table" and p.role == "table"]
    writing_paras = [p for p in text_paras if (p.role in ("body", "note") or p.role.startswith("L"))
                     and len(p.content) >= 15]
    endings = Counter(e for e in (classify_ending(p.content) for p in writing_paras) if e)
    total_end = sum(endings.values()) or 1
    gae = sum(v for k, v in endings.items() if "개조식" in k)

    return DocProfile(
        path=str(source),
        title=title_text or meta.get("title", "") or Path(str(source)).stem,
        creator=meta.get("creator", ""),
        page=page,
        body={"font": body_font, "size": body_size,
              "line": _mode(p.para["line"] for p in body_para) or 160,
              "line_type": _mode(p.para.get("line_type", "PERCENT") for p in body_para) or "PERCENT",
              "align": _mode(p.para["align"] for p in body_para) or "JUSTIFY"},
        title_style=title_style,
        levels=levels,
        notes=notes,
        tables={"count": len(tables),
                "avg_cols": round(statistics.mean(t.table["cols"] for t in tables), 1) if tables else 0,
                "head_fill": _mode(t.table["head_fill"] for t in tables),
                "head_bold": _mode(t.table["head_bold"] for t in tables)},
        writing={"gaejosik_ratio": round(gae / total_end, 2), "endings": dict(endings.most_common(5)),
                 "avg_len": round(statistics.mean(len(p.content) for p in writing_paras)) if writing_paras else 0},
        headings=[p.content for p in text_paras if p.role == "L1"],
        paragraphs=paras,
        section=sec_path,
        stats={"paragraphs": len(text_paras), "chars": sum(len(p.text) for p in text_paras),
               "tables": len(tables), "figures": sum(1 for p in paras if p.role == "figure"),
               "footnotes": sum(len(p.footnotes) for p in paras)},
        page_breaks=_page_break_habit(paras),
    )


def _page_break_habit(paras: list[Para]) -> dict:
    """역할별로 '새 쪽에서 시작'하는 비율. 맨 처음 나오는 문단은 빼고 센다 (첫 쪽은 원래 새 쪽)."""
    out = {}
    for role in ("L1", "table", "title"):
        items = [p for p in paras if p.role == role][1:]
        if items:
            out[role] = round(sum(1 for p in items if p.page_break) / len(items), 2)
    return out


# ---------------------------------------------------------------- 직원 대표 서식
def _distance(a: DocProfile, b: DocProfile) -> float:
    d = abs(a.body["size"] - b.body["size"]) + abs(a.body["line"] - b.body["line"]) / 20
    d += 0 if a.body["font"] == b.body["font"] else 1
    ma, mb = a.page.get("margins", {}), b.page.get("margins", {})
    d += sum(abs(ma.get(k, 0) - mb.get(k, 0)) for k in ("top", "bottom", "left", "right")) / 10
    ka, kb = set(a.level_keys), set(b.level_keys)
    d += 2 * (1 - len(ka & kb) / len(ka | kb)) if ka | kb else 0
    ta = a.title_style["size"] if a.title_style else a.body["size"]
    tb = b.title_style["size"] if b.title_style else b.body["size"]
    d += abs(ta - tb) / 4 + abs(a.writing["gaejosik_ratio"] - b.writing["gaejosik_ratio"])
    return d


@dataclass
class EmployeeProfile:
    name: str
    docs: list[DocProfile]
    representative: DocProfile
    summary: dict

    @classmethod
    def build(cls, name: str, docs: list[DocProfile]) -> "EmployeeProfile":
        if not docs:
            raise ValueError(f"{name}: 분석할 문서가 없습니다.")
        rep = min(docs, key=lambda d: sum(_distance(d, o) for o in docs))
        n = len(docs)

        def agree(values):
            v = _mode(values)
            return v, sum(1 for x in values if x == v)

        font, font_n = agree([d.body["font"] for d in docs])
        size, size_n = agree([d.body["size"] for d in docs])
        line, line_n = agree([d.body["line"] for d in docs])
        seq, seq_n = agree([tuple(d.level_keys) for d in docs])

        # 수준별 스타일: 모든 문서의 같은 기호를 묶는다
        by_key: dict[str, list[tuple[int, dict]]] = {}
        for d in docs:
            for rank, lv in enumerate(d.levels):
                by_key.setdefault(lv["key"], []).append((rank, lv))
        levels = []
        for key, items in by_key.items():
            lvs = [lv for _, lv in items]
            levels.append({
                "key": key, "label": lvs[0]["label"], "docs": len(items),
                "rank": statistics.mean(r for r, _ in items),
                "font": _mode(lv["font"] for lv in lvs), "size": _mode(lv["size"] for lv in lvs),
                "bold": _mode(lv["bold"] for lv in lvs), "color": _mode(lv["color"] for lv in lvs),
                "indent_pt": _mode(lv["indent_pt"] for lv in lvs),
                "avg_len": round(statistics.mean(lv["avg_len"] for lv in lvs)),
                "examples": _interleave([lv["examples"] for lv in lvs])[:6],
            })
        levels = [lv for lv in levels if lv["docs"] * 2 >= n or n == 1]
        levels.sort(key=lambda lv: lv["rank"])

        notes = [lv for d in docs for lv in d.notes]
        endings = Counter()
        for d in docs:
            endings.update(d.writing["endings"])
        headings = Counter(h.strip() for d in docs for h in d.headings if len(h.strip()) <= 30)
        consistency = round(100 * (font_n + size_n + line_n + seq_n) / (4 * n))

        summary = {
            "name": name,
            "doc_count": n,
            "representative": Path(rep.path).name,
            "consistency": consistency,
            "page": rep.page,
            "body": {"font": font, "size": size, "line": line, "align": rep.body["align"],
                     "line_type": rep.body.get("line_type", "PERCENT"),
                     "agree": {"font": font_n, "size": size_n, "line": line_n}},
            "title_style": rep.title_style,
            "levels": levels,
            "level_agree": seq_n,
            "notes": notes[:1],
            "tables": {"per_doc": round(sum(d.tables["count"] for d in docs) / n, 1),
                       "head_fill": _mode(d.tables["head_fill"] for d in docs),
                       "head_bold": _mode(d.tables["head_bold"] for d in docs)},
            "writing": {"gaejosik_ratio": round(statistics.mean(d.writing["gaejosik_ratio"] for d in docs), 2),
                        "endings": dict(endings.most_common(5)),
                        "avg_len": round(statistics.mean(d.writing["avg_len"] for d in docs))},
            "headings": headings.most_common(12),
            "figures": {"per_doc": round(sum(d.stats.get("figures", 0) for d in docs) / n, 1)},
            "footnotes": {"per_doc": round(sum(d.stats.get("footnotes", 0) for d in docs) / n, 1)},
            "l1_newpage": round(statistics.mean(d.page_breaks.get("L1", 0) for d in docs), 2),
            "titles": [d.title for d in docs],
            "phrases": frequent_phrases(docs),
            "ending_words": ending_words(docs),
        }
        return cls(name, docs, rep, summary)


def line_label(value: int, line_type: str = "PERCENT") -> str:
    """줄 간격 표시: 비율은 %, 고정·최소·여백 방식은 pt."""
    if line_type in (None, "PERCENT"):
        return f"{value}%"
    name = {"FIXED": "고정", "AT_LEAST": "최소", "BETWEEN_LINES": "여백"}.get(line_type, line_type)
    return f"{name} {value / 100:g}pt"



def _interleave(lists: list[list[str]]) -> list[str]:
    """여러 문서의 예시를 번갈아 (한 문서에 치우치지 않게)."""
    out, i = [], 0
    while any(i < len(x) for x in lists):
        for x in lists:
            if i < len(x) and x[i] not in out:
                out.append(x[i])
        i += 1
    return out


_WORD = re.compile(r"[가-힣A-Za-z][가-힣A-Za-z0-9·]*")
_PARTICLES = re.compile(r"(으로|에서|에게|까지|부터|이며|이고|하여|하고|하는|하며|하기|으로서|의|을|를|이|가|은|는|에|와|과|도|로|및)$")


_STOP = {"주요", "관련", "대한", "위한", "통한", "따라", "대비", "경우", "이상", "이하", "내용", "사항", "구분"}


def _content_texts(d: DocProfile) -> list[str]:
    return [p.content for p in d.paragraphs if p.kind == "p" and (p.role.startswith("L") or p.role in ("body", "note"))]


def frequent_phrases(docs: list[DocProfile], top: int = 12) -> list[str]:
    """여러 문서에 되풀이되는 두세 낱말 표현 (예: '추진 예정', '기술이전 활성화'). 숫자뿐인 말은 뺀다."""
    doc_freq, total = Counter(), Counter()
    for d in docs:
        seen = set()
        for text in _content_texts(d):
            words = _WORD.findall(text.replace("**", ""))
            for n in (2, 3):
                for i in range(len(words) - n + 1):
                    gram = words[i:i + n]
                    if any(len(w) < 2 for w in gram) or _PARTICLES.search(gram[-1]) and n == 2 and len(gram[-1]) <= 2:
                        continue
                    key = " ".join(gram)
                    total[key] += 1
                    seen.add(key)
        doc_freq.update(seen)
    need = 2 if len(docs) >= 2 else 1
    cands = [k for k, c in total.items() if doc_freq[k] >= need and (len(docs) >= 2 or c >= 2)]
    cands.sort(key=lambda k: (-doc_freq[k], -total[k], -len(k)))
    out: list[str] = []
    for k in cands:
        if not any(k in o or o in k for o in out):      # 겹치는 표현은 하나만
            out.append(k)
        if len(out) >= top:
            return out
    # 되풀이되는 표현이 적으면, 여러 문서에 나오는 핵심 낱말(조사 뗀 꼴)로 채운다
    word_doc, word_total = Counter(), Counter()
    for d in docs:
        seen = set()
        for text in _content_texts(d):
            for w in _WORD.findall(text.replace("**", "")):
                stem = _PARTICLES.sub("", w) if len(w) > 2 else w
                if len(stem) >= 2 and stem not in _STOP and not stem[0].isdigit():
                    word_total[stem] += 1
                    seen.add(stem)
        word_doc.update(seen)
    words = [w for w in word_total if word_doc[w] >= need and (len(docs) >= 2 or word_total[w] >= 2)]
    words.sort(key=lambda w: (-word_doc[w], -word_total[w], -len(w)))
    for w in words:
        if not any(w in o for o in out):
            out.append(w)
        if len(out) >= top:
            break
    return out


def ending_words(docs: list[DocProfile], top: int = 8) -> list[str]:
    """문단 끝 낱말 중 자주 쓰는 것 (예: '필요함', '예정임', '추진합니다')."""
    c = Counter()
    for d in docs:
        for text in _content_texts(d):
            words = _WORD.findall(text.replace("**", ""))
            if words and len(text) >= 8:
                c[words[-1]] += 1
    return [w for w, n in c.most_common(top * 2) if n >= 2][:top]
