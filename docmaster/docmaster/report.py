"""대표 서식 요약 화면(HTML). Qt QTextBrowser 가 그릴 수 있는 단순한 HTML만 쓴다."""
from __future__ import annotations

import re
from html import escape

from .analyzer import ALIGN_KO, EmployeeProfile, line_label
from .composer import NUM_RE, Block, number_marker

ACCENT = "#1f5f8b"


def _pt(v) -> str:
    return f"{v:g}pt" if isinstance(v, (int, float)) else "-"


def _agree(n: int, total: int) -> str:
    color = "#2e7d32" if n == total else ("#b26a00" if n * 2 >= total else "#c62828")
    return f'<span style="color:{color}">({n}/{total} 문서 일치)</span>'


def profile_html(prof: EmployeeProfile) -> str:
    s = prof.summary
    n = s["doc_count"]
    page = s["page"] or {}
    m = page.get("margins", {})
    body = s["body"]
    ts = s["title_style"]
    w = s["writing"]
    style = "개조식" if w["gaejosik_ratio"] >= 0.7 else ("서술식" if w["gaejosik_ratio"] <= 0.3 else "혼용")

    h = [f'<h2 style="color:{ACCENT};margin-bottom:2px">{escape(prof.name)}의 대표 서식</h2>',
         f'<p style="color:#555;margin-top:0">분석 문서 {n}건 · 서식 일관성 <b>{s["consistency"]}%</b>'
         f' · 기준 문서 <b>{escape(s["representative"])}</b> (가장 전형적인 문서)</p>']

    rows = [
        ("용지·여백", f'{page.get("paper", "-")} {"가로" if page.get("landscape") else "세로"} · '
                     f'위 {m.get("top", "-")} / 아래 {m.get("bottom", "-")} / 왼쪽 {m.get("left", "-")} / '
                     f'오른쪽 {m.get("right", "-")} mm'),
        ("본문 글꼴", f'{escape(body["font"] or "-")} {_agree(body["agree"]["font"], n)}'),
        ("본문 크기", f'{_pt(body["size"])} {_agree(body["agree"]["size"], n)}'),
        ("줄 간격", f'{line_label(body["line"], body.get("line_type"))} {_agree(body["agree"]["line"], n)} · 정렬 {ALIGN_KO.get(body["align"], body["align"])}'),
        ("제목", (f'{escape(ts["font"])} {_pt(ts["size"])}{" 굵게" if ts["bold"] else ""} · '
                 f'{ALIGN_KO.get(ts["align"], ts["align"])} 정렬{" · 표(상자) 안에 제목" if ts["in_table"] else ""}')
         if ts else "뚜렷한 제목 서식 없음"),
        ("문체", f'{style} (개조식 {round(w["gaejosik_ratio"] * 100)}%) · 문단 평균 {w["avg_len"]}자'),
        ("표", f'문서당 {s["tables"]["per_doc"]}개'
              + (f' · 머리행 색 <span style="background:{s["tables"]["head_fill"]}">&nbsp;&nbsp;&nbsp;&nbsp;</span> '
                 f'{s["tables"]["head_fill"]}' if s["tables"]["head_fill"] else "")),
    ]
    h.append('<table cellspacing="0" cellpadding="5" width="100%" style="border-collapse:collapse">')
    for k, v in rows:
        h.append(f'<tr><td width="90" style="background:#f1f5f9;border-bottom:1px solid #e2e8f0"><b>{k}</b></td>'
                 f'<td style="border-bottom:1px solid #e2e8f0">{v}</td></tr>')
    h.append("</table>")

    h.append(f'<h3 style="color:{ACCENT}">문단 수준 체계 {_agree(s["level_agree"], n)}</h3>')
    if s["levels"]:
        h.append('<table cellspacing="0" cellpadding="5" width="100%" style="border-collapse:collapse">')
        h.append('<tr style="background:#f1f5f9"><th align="left">수준</th><th align="left">기호</th>'
                 '<th align="left">글꼴·크기</th><th align="left">들여쓰기</th><th align="left">예시</th></tr>')
        for i, lv in enumerate(s["levels"], 1):
            ex = escape(lv["label"] + " " + lv["examples"][0]) if lv["examples"] else ""
            h.append(f'<tr><td>{i}수준</td><td style="font-size:15pt"><b>{escape(lv["label"])}</b></td>'
                     f'<td>{escape(lv["font"] or "")} {_pt(lv["size"])}{" 굵게" if lv["bold"] else ""}</td>'
                     f'<td>{lv["indent_pt"]:g}pt</td>'
                     f'<td style="color:#333">{ex}</td></tr>')
        h.append("</table>")
    else:
        h.append("<p>머리기호 없이 일반 문단으로 씁니다.</p>")

    if s["headings"]:
        h.append(f'<h3 style="color:{ACCENT}">자주 쓰는 대제목</h3><p>'
                 + " · ".join(f'{escape(t)}<span style="color:#888"> {c}</span>' for t, c in s["headings"])
                 + "</p>")
    if w["endings"]:
        h.append(f'<h3 style="color:{ACCENT}">문장 끝맺음</h3><p>'
                 + " · ".join(f"{escape(k)} {v}" for k, v in w["endings"].items()) + "</p>")
    h.append(f'<h3 style="color:{ACCENT}">분석한 문서</h3><ul>'
             + "".join(f"<li>{escape(t)}</li>" for t in s["titles"]) + "</ul>")
    return "\n".join(h)


def blocks_html(blocks: list[Block], prof: EmployeeProfile) -> str:
    """만들어질 문서의 내용 미리보기 (실제 글꼴·간격은 한글에서 확인)."""
    keys = [lv["key"] for lv in prof.representative.levels]
    counters: dict[int, int] = {}
    out = ['<div style="font-size:11pt">']
    notes: list[str] = []

    def fn(m):
        notes.append(m.group(1))
        return f"<sup>{len(notes)})</sup>"

    for b in blocks:
        t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", escape(b.text))
        t = re.sub(r"\[\^([^\]]+)\]", fn, t)
        if b.kind == "title":
            out.append(f'<p align="center" style="font-size:16pt"><b>{t}</b></p>')
        elif b.kind == "meta":
            out.append(f'<p align="right" style="color:#555">{t}</p>')
        elif b.kind == "item":
            lvl = min(b.level, len(keys)) if keys else 1
            counters[lvl] = counters.get(lvl, 0) + 1
            for k in [k for k in counters if k > lvl]:
                counters[k] = 0
            ind = (lvl - 1) * 18
            mark = number_marker(keys[lvl - 1], counters[lvl]) if keys else "·"
            weight = "<b>" if lvl == 1 else ""
            out.append(f'<p style="margin-left:{ind}px">{weight}{escape(mark)} {t}{"</b>" if weight else ""}</p>')
        elif b.kind == "note":
            out.append(f'<p style="margin-left:36px;color:#444">※ {t}</p>')
        elif b.kind == "table":
            if b.text:
                out.append(f'<p align="right" style="color:#555;font-size:9pt">{t}</p>')
            out.append('<table border="1" cellspacing="0" cellpadding="4" style="border-collapse:collapse">')
            rows = b.rows
            for i, r in enumerate(rows):
                bg = ' style="background:#e8eef5"' if i == 0 else ""
                cells = []
                for j, c in enumerate(r):
                    if j == 0 and i > 1 and c and c == rows[i - 1][0]:
                        continue                                  # 위 칸과 병합
                    span = 1
                    if j == 0 and i > 0:
                        while i + span < len(rows) and rows[i + span][0] == c and c:
                            span += 1
                    align = ' align="right"' if i and j and NUM_RE.match(c) else ""
                    rs = f' rowspan="{span}"' if span > 1 else ""
                    cells.append(f"<td{rs}{align}>{escape(c) or '&nbsp;'}</td>")
                out.append(f"<tr{bg}>" + "".join(cells) + "</tr>")
            out.append("</table>")
        elif b.kind == "figure":
            out.append('<table width="100%" cellpadding="18" style="border:1px dashed #999"><tr>'
                       f'<td align="center" style="color:#666">{t if t.startswith("[") else "[그림] " + t}</td></tr></table>')
        elif b.kind == "caption":
            out.append(f'<p align="center" style="color:#444">{t}</p>')
        elif b.kind == "label":
            out.append(f"<p><b>{escape(b.name)}</b>&nbsp;&nbsp;{t}</p>")
        elif b.kind in ("org", "sign"):
            src = next((p.text.strip() for p in prof.representative.paragraphs if p.role == b.kind), "")
            size = "18pt" if b.kind == "org" else "15pt"
            out.append(f'<p align="center" style="font-size:{size}"><b>{escape(src)}</b></p>')
        elif b.kind == "empty":
            out.append("<p>&nbsp;</p>")
        else:
            out.append(f"<p>{t}</p>")
    if notes:
        out.append('<hr style="width:30%;margin-left:0">')
        out.extend(f'<p style="font-size:9pt;color:#444">{i}) {n}</p>' for i, n in enumerate(notes, 1))
    out.append("</div>")
    return "\n".join(out)
