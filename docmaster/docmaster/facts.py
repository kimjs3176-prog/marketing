"""요청사항에 적힌 사실(수치·날짜·시각·따옴표 속 이름)이 초안에 실제로 들어갔는지 검사한다."""
from __future__ import annotations

import re

from .composer import Block

_UNIT = (r"%p|%|건|개사|개소|개|명|곳|회|차|배|점|톤|ha|㎡|㎏|kg|t|시간|일|주|개월|년|월|"
         r"원|천\s?원|만\s?원|백만\s?원|천만\s?원|억\s?원|조\s?원|억|조|만")
FACT_PATTERNS = [
    re.compile(r"\d{4}\s*\.\s*\d{1,2}\s*\.(?:\s*\d{1,2}\s*\.)?"),                       # 2027. 3. 15.
    re.compile(r"\d{1,2}\s*:\s*\d{2}"),                                                  # 14:00
    re.compile(r"[+\-−△▲]?\d[\d,]*(?:\.\d+)?\s*(?:" + _UNIT + r")(?![가-힣])"),          # 450건, 40억 원
    re.compile(r"[+\-−△▲]?\d[\d,]*(?:\.\d+)?\s*(?:" + _UNIT + r")"),                     # 40억원을 (조사 붙은 꼴)
    re.compile(r"[“\"「『‘']([^”\"」』’']{2,40})[”\"」』’']"),                              # “행사명”, 「사업명」
]


def _norm(text: str) -> str:
    return re.sub(r"[\s,·]", "", text).replace("−", "-")


def extract_facts(request: str) -> list[str]:
    """요청사항에서 초안에 꼭 들어가야 할 사실 조각을 순서대로 (겹치는 것은 긴 것만)."""
    spans: list[tuple[int, int, str]] = []
    for rx in FACT_PATTERNS:
        for m in rx.finditer(request or ""):
            g = m.group(1) if m.groups() else m.group(0)
            s, e = (m.start(1), m.end(1)) if m.groups() else (m.start(), m.end())
            if len(_norm(g)) >= 2:
                spans.append((s, e, g.strip()))
    spans.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    out, last_end = [], -1
    for s, e, g in spans:
        if s >= last_end:
            out.append(g)
            last_end = e
    seen, uniq = set(), []
    for g in out:
        if _norm(g) not in seen:
            seen.add(_norm(g))
            uniq.append(g)
    return uniq


def blocks_text(blocks: list[Block]) -> str:
    parts = []
    for b in blocks:
        parts.append(b.text)
        parts.extend(c for r in b.rows for c in r)
    return "\n".join(parts).replace("**", "")


def missing_facts(request: str, blocks: list[Block]) -> list[str]:
    """요청사항의 사실 중 초안에 없는 것."""
    body = _norm(blocks_text(blocks))
    return [f for f in extract_facts(request) if _norm(f) not in body]
