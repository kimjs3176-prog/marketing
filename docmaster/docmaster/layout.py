"""쪽 수 추정: 직원 문서의 쪽 크기·여백과 역할별 글자 크기·줄 간격·들여쓰기로 초안이 몇 쪽이 될지 어림한다.

한글의 실제 줄 배치(자간·장평·낱말 단위 줄바꿈)를 그대로 재현하지는 않는다. 분량 맞추기용 어림값이다.
"""
from __future__ import annotations

import math

from . import analyzer as az
from .composer import Block, column_widths

HWP_PER_MM = 7200 / 25.4
LENGTH_TARGET = {"반 쪽": 0.5, "1쪽": 1.0, "2쪽": 2.0, "3쪽 이상": None}


def _em_len(text: str) -> float:
    """글자 폭을 '전각 글자(한글) 1개 = 1' 로 센 길이."""
    return sum(1.0 if ord(ch) > 0x2E7F else (0.3 if ch == " " else 0.55) for ch in text)


def _line_height(size_pt: float, para: dict) -> float:
    em = size_pt * 100
    value = para.get("line", 160)
    kind = para.get("line_type", "PERCENT")
    if kind == "FIXED":
        return value
    if kind == "BETWEEN_LINES":
        return em + value
    if kind == "AT_LEAST":
        return max(em, value)
    return em * value / 100


def _text_height(text: str, size_pt: float, para: dict, width: float) -> float:
    em = size_pt * 100
    avail = max(width - para.get("left", 0) - max(para.get("right", 0), 0), em * 5)
    lines = max(1, math.ceil(_em_len(text) * em / avail))
    return lines * _line_height(size_pt, para) + para.get("prev", 0) + para.get("next", 0)


class PageEstimator:
    def __init__(self, doc: az.DocProfile):
        self.doc = doc
        page = doc.page or {}
        m = page.get("margins", {})
        w_mm, h_mm = page.get("width_mm", 210), page.get("height_mm", 297)
        self.width = (w_mm - m.get("left", 20) - m.get("right", 20)) * HWP_PER_MM
        self.height = (h_mm - m.get("top", 20) - m.get("bottom", 15) - m.get("header", 15) - m.get("footer", 15)) \
            * HWP_PER_MM
        self.slots: dict[str, az.Para] = {}
        for p in doc.paragraphs:
            self.slots.setdefault(p.role, p)
        self.depth = len(doc.levels)
        self.fallback = next((p for p in doc.paragraphs if p.kind == "p"), None)

    def _slot(self, *roles: str) -> az.Para | None:
        for r in roles:
            if r in self.slots:
                return self.slots[r]
        return self.fallback

    def block_height(self, b: Block) -> float:
        text = b.text.replace("**", "")
        if b.kind == "item":
            lvl = min(b.level, self.depth) if self.depth else 1
            s = self._slot(f"L{lvl}", "body")
            return _text_height("ㅇ " + text, s.char["size"], s.para, self.width) if s else 0
        if b.kind == "table":
            rows = [r for r in b.rows if r] or [[""]]
            ncol = max(len(r) for r in rows)
            rows = [r + [""] * (ncol - len(r)) for r in rows]
            proto = self._slot("table")
            size = (proto.table or {}).get("cell_size") if proto and proto.table else None
            size = size or (self._slot("body").char["size"] if self._slot("body") else 10)
            cell_para = {"line": 130, "left": 0, "prev": 0, "next": 0}
            widths = column_widths(rows, self.width)
            total = 0.0
            for r in rows:
                h = max(_text_height(c or " ", size, cell_para, w - 1020) for c, w in zip(r, widths))
                total += max(h + 282, 1500)
            return total + 566 + (self._height_of("unit", b.text) if b.text else 0)
        if b.kind == "figure":
            h = b.size[1] if b.size and len(b.size) > 1 and b.size[1] else 17000
            return min(h, self.height * 0.7) + 600
        if b.kind == "empty":
            s = self._slot("empty", "body")
            return _line_height(s.char["size"], s.para) if s else 1600
        if b.kind in ("org", "sign"):
            s = self._slot(b.kind)
            return _text_height(s.text if s else "기관", s.char["size"], s.para, self.width) if s else 0
        role = {"title": "title", "meta": "meta", "note": "note", "caption": "caption", "label": "label"}.get(b.kind, "body")
        return self._height_of(role, text)

    def _height_of(self, role: str, text: str) -> float:
        s = self._slot(role, "body")
        if s is None:
            return 0
        if s.kind == "table":                       # 표 안의 제목 상자
            size = s.char["size"]
            return _text_height(text, size, {"line": 130}, self.width) + 1500
        return _text_height(text, s.char["size"], s.para, self.width)

    def pages(self, blocks: list[Block]) -> float:
        used, full = 0.0, 0
        for b in blocks:
            h = self.block_height(b)
            if b.page_break and used > 0:
                full, used = full + 1, 0.0
            if used + h > self.height and used > 0:
                full, used = full + 1, 0.0
            used += h
        return round(full + used / self.height, 2)


def estimate_pages(doc: az.DocProfile, blocks: list[Block]) -> float:
    return PageEstimator(doc).pages(blocks)


def length_feedback(pages: float, length: str) -> str | None:
    """요청 분량과 크게 다르면 AI 에게 줄 고쳐쓰기 지시, 맞으면 None."""
    target = LENGTH_TARGET.get(length)
    if target is None:
        return None
    if pages > target * 1.15 + 0.1:
        return (f"[분량 조정] 앞선 초안은 이 서식으로 약 {pages:.1f}쪽입니다. {length} 안에 들어가도록 줄여 다시 작성하세요. "
                "문단 수와 문장 길이를 줄이고, 표는 핵심 행만 남기세요. 요청 자료의 수치·사실은 빼지 마세요.")
    if target >= 1 and pages < target * 0.6:
        return (f"[분량 조정] 앞선 초안은 이 서식으로 약 {pages:.1f}쪽으로 짧습니다. {length} 분량이 되도록 "
                "근거·세부 내용을 보강해 다시 작성하세요. 확인되지 않은 수치는 지어내지 말고 자리표시로 두세요.")
    return None
