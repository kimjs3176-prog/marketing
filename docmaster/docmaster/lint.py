"""공문서 표기 규칙 점검 (행정안전부 「2025 공문서 작성법」 중 기계적으로 판단할 수 있는 것).

각 문제는 Issue 로 돌려주고, 안전하게 고칠 수 있는 것은 fix(바꿀 글)를 함께 준다.
문체(개조식/서술식)는 그 직원의 습관과 다른 문장만 알린다 — 직원 서식을 따르는 것이 이 프로그램의 원칙.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .composer import Block

ACRONYMS = {"R&D": "연구 개발(R&D)", "MOU": "업무 협약(MOU)", "IT": "정보 기술(IT)", "Q&A": "질의응답",
            "OECD": "경제협력개발기구(OECD)", "1F": "1층", "2F": "2층", "3F": "3층", "B1": "지하 1층",
            "3D": "3차원(3D)", "G20": "세계20개국금융정상회의(G20)", "TF": "전담 조직(TF)", "KPI": "핵심 성과 지표(KPI)"}


@dataclass
class Issue:
    block: int          # 블록 번호 (0부터)
    rule: str           # 날짜·시간·금액·약어·붙임·끝 표시·괄호·문체
    message: str
    found: str = ""
    fix: str | None = None      # found 를 이 글로 바꾸면 된다 (None 이면 사람이 판단)

    def where(self) -> str:
        return f"{self.block + 1}번째 문단"


_DATE_LOOSE = re.compile(r"(?<![\d.])(\d{4})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{1,2})(?![\d])(\s*\.)?")
_DATE_OK = re.compile(r"^\d{4}\. [1-9]\d?\. [1-9]\d?\.$")
_DATE_KO = re.compile(r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일")
_YEAR_SHORT = re.compile(r"[‘'’](\d{2})\s*\.\s*(\d{1,2})\s*\.")
_DOW_AFTER = re.compile(r"(?<![\d.])(\d{4})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{1,2})\s*\.?\s*\(([월화수목금토일])\)\.?")
_AMPM = re.compile(r"(오전|오후|낮|밤|저녁|새벽)\s*(\d{1,2})\s*시(?:\s*(\d{1,2})\s*분)?")
_TIME_SPACED = re.compile(r"(?<!\d)(\d{1,2})\s+:\s*(\d{2})(?!\d)|(?<!\d)(\d{1,2}):\s+(\d{2})(?!\d)")
_TIME_ONE = re.compile(r"(?<![\d:.])([0-9]):([0-5]\d)(?!\d)")
_TIME_SI = re.compile(r"(\d{2}:\d{2})\s*시")
_THOUSAND_WON = re.compile(r"(?<![\d,])(\d{1,3}(?:,\d{3})*|\d+)\s*천\s*원")
_PLAIN_WON = re.compile(r"(?<![\d,.])(\d{4,})(\s*원)")
_ATTACH_COLON = re.compile(r"^(\s*붙\s*임)\s*[:：]\s*")


def _fmt(n: int) -> str:
    return f"{n:,}"


def _check_text(i: int, text: str) -> list[Issue]:
    out: list[Issue] = []
    t = text.replace("**", "")
    dow_spans = []
    for m in _DOW_AFTER.finditer(t):            # 요일 붙은 날짜: 2025. 1. 6.(월)
        good = f"{m.group(1)}. {int(m.group(2))}. {int(m.group(3))}.({m.group(4)})"
        dow_spans.append((m.start(), m.end()))
        if m.group(0) != good:
            out.append(Issue(i, "날짜", "날짜는 '2025. 1. 6.(월)'처럼 쓰고 요일은 마지막 온점 뒤 괄호에 씁니다.",
                             m.group(0), good))
    for m in _DATE_LOOSE.finditer(t):
        if any(s <= m.start() < e for s, e in dow_spans):
            continue
        y, mo, d = m.group(1), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            good = f"{y}. {mo}. {d}."
            if not _DATE_OK.match(m.group(0).strip()):
                out.append(Issue(i, "날짜", "날짜는 '2025. 1. 6.'처럼 숫자 뒤에 온점, 월·일 앞에 0 없이 씁니다.",
                                 m.group(0).strip(), good))
    for m in _DATE_KO.finditer(t):
        out.append(Issue(i, "날짜", "연·월·일 글자 대신 온점으로 씁니다.", m.group(0),
                         f"{m.group(1)}. {int(m.group(2))}. {int(m.group(3))}."))
    for m in _YEAR_SHORT.finditer(t):
        out.append(Issue(i, "날짜", "연도를 줄여 쓰지 않습니다.", m.group(0), f"20{m.group(1)}. {int(m.group(2))}."))
    for m in _AMPM.finditer(t):
        h = int(m.group(2)) + (12 if m.group(1) in ("오후", "저녁", "밤") and int(m.group(2)) < 12 else 0)
        h = 0 if m.group(1) in ("밤",) and h == 24 else h
        fix = f"{h:02d}:{int(m.group(3)):02d}" if m.group(3) else f"{h:02d}시"
        out.append(Issue(i, "시간", "시간은 24시각제 숫자로 씁니다 (오전·오후 쓰지 않음).", m.group(0), fix))
    for m in _TIME_SPACED.finditer(t):
        h, mi = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        out.append(Issue(i, "시간", "시와 분 사이 쌍점 양쪽을 띄우지 않습니다.", m.group(0), f"{int(h):02d}:{mi}"))
    for m in _TIME_ONE.finditer(t):
        out.append(Issue(i, "시간", "10 미만의 시에는 0을 넣습니다 (09:00).", m.group(0), f"0{m.group(1)}:{m.group(2)}"))
    for m in _TIME_SI.finditer(t):
        out.append(Issue(i, "시간", "'13:00시'처럼 쌍점 표기 뒤에 '시'를 붙이지 않습니다.", m.group(0), m.group(1)))
    for m in _THOUSAND_WON.finditer(t):
        n = int(m.group(1).replace(",", "")) * 1000
        out.append(Issue(i, "금액", "금액은 '천원' 단위로 줄이지 않고 숫자로 씁니다.", m.group(0), f"{_fmt(n)}원"))
    for m in _PLAIN_WON.finditer(t):
        out.append(Issue(i, "금액", "금액에는 세 자리마다 쉼표를 찍고 '원' 앞을 띄우지 않습니다.", m.group(0),
                         f"{_fmt(int(m.group(1)))}원"))
    for abbr, full in ACRONYMS.items():
        for m in re.finditer(rf"(?<![A-Za-z0-9&(]){re.escape(abbr)}(?![A-Za-z0-9&)])", t):
            if t[max(0, m.start() - 1):m.start()] == "(" or full in t:
                continue
            out.append(Issue(i, "약어", "외국 문자 약어는 한글로 풀어 쓰고 필요하면 괄호에 넣습니다.", abbr, full))
    m = _ATTACH_COLON.match(t)
    if m:
        out.append(Issue(i, "붙임", "'붙임' 다음에는 쌍점 없이 두 칸 띄웁니다.", m.group(0), "붙임  "))
    if t.count("(") != t.count(")"):
        out.append(Issue(i, "괄호", "여는 괄호와 닫는 괄호의 수가 다릅니다.", ""))
    return out


def lint_blocks(blocks: list[Block], gaejosik_ratio: float | None = None) -> list[Issue]:
    """블록 전체를 점검한다. gaejosik_ratio 를 주면 그 직원 문체와 다른 문장도 알린다."""
    issues: list[Issue] = []
    for i, b in enumerate(blocks):
        texts = [b.text] + [c for r in b.rows for c in r]
        for t in texts:
            if t:
                issues.extend(_check_text(i, t))
        if gaejosik_ratio is not None and b.kind in ("item", "body", "note") and len(b.text) >= 12:
            end = re.sub(r"[\s.)\]」]+$", "", b.text.replace("**", ""))
            if gaejosik_ratio >= 0.7 and re.search(r"(니다|습니다|이다|한다|된다)$", end):
                issues.append(Issue(i, "문체", "이 직원은 개조식(~함·~임·명사형)으로 쓰는데 서술형 문장입니다.", end[-6:]))
            elif gaejosik_ratio <= 0.3 and re.search(r"[함임음됨]$", end):
                issues.append(Issue(i, "문체", "이 직원은 서술식(~합니다)으로 쓰는데 개조식 문장입니다.", end[-6:]))
    # 공문: 본문(또는 붙임 줄) 끝에 '끝.'
    if any(b.kind in ("label", "org") for b in blocks):
        content = [i for i, b in enumerate(blocks) if b.kind in ("item", "body", "note", "table", "label")
                   and not (b.kind == "label" and b.name in ("수신", "제목", "경유", "참조"))]
        if content and not any("끝." in (blocks[i].text or "") for i in content):
            last = content[-1]
            issues.append(Issue(last, "끝 표시", "공문은 본문(붙임이 있으면 붙임 줄) 끝에 두 칸 띄우고 '끝.'을 씁니다.",
                                "", "  끝."))
    return issues


def apply_fixes(blocks: list[Block], issues: list[Issue]) -> tuple[list[Block], int]:
    """고칠 수 있는 문제를 고친 새 블록 목록과 고친 건수."""
    out = [Block(b.kind, b.text, b.level, [list(r) for r in b.rows], b.header, b.name, b.page_break, b.size)
           for b in blocks]
    n = 0
    for iss in issues:
        if iss.fix is None:
            continue
        b = out[iss.block]
        if iss.rule == "끝 표시":
            if b.kind == "table":
                continue
            b.text = b.text.rstrip() + iss.fix
            n += 1
            continue
        if iss.found and iss.found in b.text:
            b.text = b.text.replace(iss.found, iss.fix, 1)
            n += 1
            continue
        for r in b.rows:
            for ci, c in enumerate(r):
                if iss.found and iss.found in c:
                    r[ci] = c.replace(iss.found, iss.fix, 1)
                    n += 1
                    break
            else:
                continue
            break
    return out, n
