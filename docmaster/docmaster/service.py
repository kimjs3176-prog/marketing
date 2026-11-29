"""화면·명령줄 공용: 대표 서식으로 문서(템플릿 또는 초안)를 만든다."""
from __future__ import annotations

from .analyzer import DocProfile, EmployeeProfile
from .composer import Block, Composer, template_blocks
from .drafter import DEFAULT_MODEL, draft_with_claude, offline_draft


def make_blocks(profile: EmployeeProfile, mode: str, topic: str = "", request: str = "", length: str = "1쪽",
                dept: str = "", keep_headings: bool = True, api_key: str | None = None,
                model: str = DEFAULT_MODEL, include_examples: bool = True,
                base: DocProfile | None = None) -> list[Block]:
    base = base or profile.representative
    if mode == "template":
        return template_blocks(base, keep_headings=keep_headings, title=topic.strip() or None)
    if mode == "draft":
        return draft_with_claude(profile, topic, request, length, dept, api_key=api_key, model=model,
                                 include_examples=include_examples)
    if mode == "outline":
        return offline_draft(profile, topic, dept)
    raise ValueError(mode)


def render(profile: EmployeeProfile, blocks: list[Block], base: DocProfile | None = None) -> bytes:
    base = base or profile.representative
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
