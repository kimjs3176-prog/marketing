"""화면·명령줄 공용: 대표 서식으로 문서(템플릿 또는 초안)를 만든다."""
from __future__ import annotations

from .analyzer import DocProfile, EmployeeProfile
from .composer import Block, Composer, frame_blocks, template_blocks
from .drafter import DEFAULT_MODEL, draft_with_claude, offline_draft
from .facts import missing_facts


def make_blocks(profile: EmployeeProfile, mode: str, topic: str = "", request: str = "", length: str = "1쪽",
                dept: str = "", keep_headings: bool = True, api_key: str | None = None,
                model: str = DEFAULT_MODEL, include_examples: bool = True,
                base: DocProfile | None = None, client=None) -> list[Block]:
    base = base or profile.representative
    if mode == "template":
        return template_blocks(base, keep_headings=keep_headings, title=topic.strip() or None)
    if mode == "draft":
        def ask(req: str) -> list[Block]:
            return draft_with_claude(profile, topic, req, length, dept, api_key=api_key, model=model,
                                     include_examples=include_examples, client=client)
        blocks = ask(request)
        missing = missing_facts(request, blocks)
        if missing:      # 요청 자료가 빠졌으면 한 번 더: 빠진 항목을 짚어 다시 쓰게 한다
            retry = ask(request + "\n\n[반드시 반영] 앞선 초안에 다음 내용이 빠졌습니다. 아래 표기 그대로 모두 넣어 "
                        "다시 작성하세요: " + ", ".join(missing))
            if len(missing_facts(request, retry)) < len(missing):
                blocks = retry
        return frame_blocks(base, blocks)
    if mode == "outline":
        return offline_draft(profile, topic, dept)
    raise ValueError(mode)


def pick_base(profile: EmployeeProfile, blocks: list[Block]) -> DocProfile:
    """만들 내용에 필요한 서식(표·※·수준 깊이)을 가진 문서 중 대표 문서에 가장 가까운 것."""
    from .analyzer import _distance
    rep = profile.representative
    need_table = any(b.kind == "table" and b.rows and (len(b.rows) > 1 or len(b.rows[0]) > 1) for b in blocks)
    need_note = any(b.kind == "note" for b in blocks)
    depth = max((b.level for b in blocks if b.kind == "item"), default=0)

    def missing(d: DocProfile) -> int:
        roles = {p.role for p in d.paragraphs}
        grid = any(p.role == "table" and p.table and p.table["cells"] > 1 and p is not d.paragraphs[0]
                   for p in d.paragraphs)
        return (need_table and not grid) + (need_note and "note" not in roles) + max(0, depth - len(d.levels))

    return min(profile.docs, key=lambda d: (missing(d), d is not rep, _distance(d, rep)))


def render(profile: EmployeeProfile, blocks: list[Block], base: DocProfile | None = None) -> bytes:
    base = base or pick_base(profile, blocks)
    title = next((b.text for b in blocks if b.kind == "title"), "")
    return Composer(base).compose(blocks, title_for_meta=title)


def verify(data: bytes) -> list[str]:
    """python-hwpx 검증기로 한글에서 열 수 있는 문서인지 확인한다. 문제가 없으면 빈 목록."""
    try:
        from hwpx import validate_editor_open_safety
    except ImportError:
        return []
    try:
        report = validate_editor_open_safety(data)
    except Exception as e:  # noqa: BLE001
        return [f"검증기 실행 실패: {e}"]
    if report.ok:
        return []
    issues = [str(i) for i in report.validate_package.issues] + [str(i) for i in report.validate_document.issues]
    issues += [str(e) for e in report.blocking_package_errors]
    if not report.reopen_ok:
        issues.append(f"다시 열기 실패: {report.reopen_error}")
    return issues or [report.summary if isinstance(report.summary, str) else "검증 경고"]
