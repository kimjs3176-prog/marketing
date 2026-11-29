"""초안 검토·수정 화면용: 블록 ↔ 편집 행 변환, 장(대제목 단위) 범위 찾기."""
from __future__ import annotations

from dataclasses import dataclass

from .composer import Block

KIND_LABELS = {"title": "제목", "meta": "작성 정보", "item": "항목", "body": "본문", "note": "※ 참고",
               "table": "표", "figure": "그림 자리", "caption": "그림 설명", "label": "공문 줄", "org": "기관명",
               "sign": "발신명의", "empty": "빈 줄"}
EDITABLE_KINDS = ["title", "meta", "item", "body", "note", "table", "figure", "caption", "empty"]
LABEL_KIND = {v: k for k, v in KIND_LABELS.items()}


@dataclass
class Row:
    kind: str
    level: int
    text: str
    page_break: bool = False
    block: Block | None = None      # 원래 블록 (공문 줄 이름·그림 크기 등 보존용)


def block_to_row(b: Block) -> Row:
    if b.kind == "table":
        text = "\n".join(" | ".join(r) for r in b.rows)
    elif b.kind == "label":
        text = b.text
    else:
        text = b.text
    return Row(b.kind, b.level if b.kind == "item" else 1, text, b.page_break, b)


def row_to_block(r: Row) -> Block:
    old = r.block or Block(r.kind)
    if r.kind == "table":
        rows = [[c.strip() for c in line.split("|")] for line in r.text.splitlines() if line.strip()]
        caption = old.text if old.kind == "table" else ""
        return Block("table", caption, 1, rows or [[""]], old.header if old.kind == "table" else True,
                     page_break=r.page_break)
    return Block(r.kind, r.text.replace("\n", " ").strip(), max(1, r.level) if r.kind == "item" else 1,
                 name=old.name if r.kind == "label" else "", page_break=r.page_break,
                 size=old.size if r.kind == "figure" else ())


def section_range(blocks: list[Block], index: int) -> tuple[int, int]:
    """index 가 속한 장: 앞쪽 가장 가까운 대제목(level 1 항목)부터 다음 대제목 전까지. 대제목이 없으면 그 문단 하나."""
    starts = [i for i, b in enumerate(blocks) if b.kind == "item" and b.level == 1]
    begin = max((s for s in starts if s <= index), default=None)
    if begin is None:
        return index, index + 1
    end = min((s for s in starts if s > begin), default=len(blocks))
    # 장 끝의 공문 꼬리(붙임·발신명의)는 장에 넣지 않는다
    while end > begin + 1 and blocks[end - 1].kind in ("label", "sign"):
        end -= 1
    return begin, end


def blocks_as_text(blocks: list[Block]) -> str:
    """AI 에게 현재 초안을 보여 줄 때 쓰는 글 (번호 = 블록 번호)."""
    lines = []
    for i, b in enumerate(blocks):
        if b.kind == "table":
            body = " / ".join(" | ".join(r) for r in b.rows)
        else:
            body = b.text
        tag = f"{KIND_LABELS.get(b.kind, b.kind)}" + (f" {b.level}수준" if b.kind == "item" else "")
        lines.append(f"[{i + 1}] ({tag}) {body}")
    return "\n".join(lines)
