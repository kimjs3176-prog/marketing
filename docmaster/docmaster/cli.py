"""명령줄 사용법 (화면 없이 일괄 처리할 때)

  문서의달인.exe analyze 김보고/*.hwpx
  문서의달인.exe template 김보고/*.hwpx -o 김보고_템플릿.hwpx
  문서의달인.exe draft 김보고/*.hwpx -t "2027년 기술이전 추진계획" -r "목표 450건" -o 초안.hwpx
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from pathlib import Path

from .analyzer import EmployeeProfile, analyze_document
from .drafter import DEFAULT_MODEL, DraftError, style_brief
from .service import make_blocks, render, verify


_TMP = []


def _files(patterns: list[str]) -> list[Path]:
    """문서 경로들. .dmpack(대표 서식 꾸러미)은 풀어서 그 안의 문서를 쓴다."""
    import tempfile
    from .store import PACK_EXT, read_pack
    out = []
    for p in patterns:
        out += [Path(x) for x in (glob.glob(p) or [p])]
    docs = []
    for p in out:
        if p.suffix.lower() == PACK_EXT:
            files, manifest = read_pack(p)
            td = tempfile.TemporaryDirectory()
            _TMP.append((td, manifest))
            for name, data in files.items():
                (Path(td.name) / name).write_bytes(data)
                docs.append(Path(td.name) / name)
        elif p.suffix.lower() in (".hwpx", ".hwp"):
            docs.append(p)
    return docs


def _profile(args) -> EmployeeProfile:
    files = _files(args.files)
    if not files:
        sys.exit("분석할 한글 문서(.hwpx, .hwp)가 없습니다.")
    docs = [analyze_document(f) for f in files]
    name = args.name or (_TMP[0][1].get("employee") if _TMP else None) or docs[0].creator or "직원"
    return EmployeeProfile.build(name, docs)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="문서의달인", description="직원 HWPX 서식 분석 · 대표 템플릿 · 초안 작성")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pk = sub.add_parser("pack", help="직원 문서를 대표 서식 꾸러미(.dmpack)로 묶기 (동료와 공유용)")
    pk.add_argument("files", nargs="+")
    pk.add_argument("-n", "--name", required=True)
    pk.add_argument("-o", "--out", required=True)

    a = sub.add_parser("analyze", help="대표 서식 분석 결과 출력")
    a.add_argument("files", nargs="+")
    a.add_argument("-n", "--name")
    a.add_argument("--json", action="store_true")

    t = sub.add_parser("template", help="기본 템플릿 만들기")
    t.add_argument("files", nargs="+")
    t.add_argument("-n", "--name")
    t.add_argument("-t", "--title", default="")
    t.add_argument("--no-headings", action="store_true", help="대제목 문구도 자리표시로 바꿈")
    t.add_argument("-o", "--out", required=True)
    t.add_argument("--fix", action="store_true", help="공문서 표기 규칙 문제를 자동으로 고침")

    d = sub.add_parser("draft", help="주제로 초안 작성 (Claude API, ANTHROPIC_API_KEY 필요)")
    d.add_argument("files", nargs="+")
    d.add_argument("-n", "--name")
    d.add_argument("-t", "--topic", required=True)
    d.add_argument("-r", "--request", default="", help="요청사항·참고 자료 (파일이면 @경로)")
    d.add_argument("-l", "--length", default="1쪽")
    d.add_argument("--dept", default="")
    d.add_argument("--model", default=os.environ.get("DOCMASTER_MODEL", DEFAULT_MODEL))
    d.add_argument("--no-examples", action="store_true", help="예시 문장을 API에 보내지 않음")
    d.add_argument("--offline", action="store_true", help="API 없이 뼈대 초안만")
    d.add_argument("-o", "--out", required=True)
    d.add_argument("--fix", action="store_true", help="공문서 표기 규칙 문제를 자동으로 고침")

    args = ap.parse_args(argv)
    if args.cmd == "pack":
        from .store import Library
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            lib = Library(td)
            errors = lib.add_documents(args.name, _files(args.files))
            for e in errors:
                print(e, file=sys.stderr)
            out = lib.export_pack(lib.employees()[0], args.out)
            n = len(lib.documents(lib.employees()[0]))
        print(f"저장: {out} (문서 {n}건)")
        return 0
    prof = _profile(args)

    if args.cmd == "analyze":
        if args.json:
            print(json.dumps(prof.summary, ensure_ascii=False, indent=1))
        else:
            print(style_brief(prof))
        return 0

    if args.cmd == "template":
        blocks = make_blocks(prof, "template", topic=args.title, keep_headings=not args.no_headings)
    else:
        req = args.request
        if req.startswith("@"):
            req = Path(req[1:]).read_text(encoding="utf-8")
        try:
            from .keystore import get_api_key
            blocks = make_blocks(prof, "outline" if args.offline else "draft", topic=args.topic, request=req,
                                 api_key=get_api_key(),
                                 length=args.length, dept=args.dept, model=args.model,
                                 include_examples=not args.no_examples)
        except DraftError as e:
            print(f"초안 작성 실패: {e}", file=sys.stderr)
            return 2
    if args.cmd == "draft" and not args.offline:
        from .facts import missing_facts
        for fact in missing_facts(req, blocks):
            print(f"확인 필요: 요청 자료의 '{fact}' 가 초안에 없습니다.", file=sys.stderr)
    from .lint import apply_fixes, lint_blocks
    issues = lint_blocks(blocks, prof.summary["writing"]["gaejosik_ratio"])
    if args.fix and issues:
        blocks, n = apply_fixes(blocks, issues)
        print(f"표기 {n}곳을 고쳤습니다.")
        issues = lint_blocks(blocks, prof.summary["writing"]["gaejosik_ratio"])
    for iss in issues:
        fix = f" → {iss.fix.strip()}" if iss.fix and iss.found else ""
        print(f"표기 점검: {iss.where()} {iss.rule} '{iss.found}'{fix} — {iss.message}", file=sys.stderr)
    data = render(prof, blocks)
    for issue in verify(data):
        print(f"검증 경고: {issue}", file=sys.stderr)
    Path(args.out).write_bytes(data)
    from .service import measure_pages
    print(f"예상 분량: 약 {measure_pages(prof, blocks, data):.1f}쪽")
    print(f"저장: {args.out}  (기준 문서: {Path(prof.representative.path).name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
