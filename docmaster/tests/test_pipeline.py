"""샘플 문서로 분석 → 템플릿 → 초안(모의 API) 전 과정을 검사한다.

    cd docmaster && python -m pytest -q
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import httpx2 as httpx
import pytest
import anthropic
from hwpx import HwpxDocument, validate_editor_open_safety

from docmaster.analyzer import EmployeeProfile, analyze_document, detect_marker
from docmaster.composer import Block, number_marker
from docmaster.drafter import DRAFT_SCHEMA, draft_with_claude, offline_draft
from docmaster.service import make_blocks, render
from docmaster.store import Library

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def profiles() -> dict[str, EmployeeProfile]:
    groups: dict[str, list] = {}
    for f in sorted(SAMPLES.glob("*.hwpx")):
        d = analyze_document(f)
        groups.setdefault(d.creator, []).append(d)
    return {n: EmployeeProfile.build(n, ds) for n, ds in groups.items()}


def texts(data: bytes, tmp_path: Path) -> list[str]:
    out = tmp_path / "out.hwpx"
    out.write_bytes(data)
    report = validate_editor_open_safety(str(out))
    assert report.reopen_ok, report
    assert not report.validate_package.issues, report.validate_package.issues
    assert not report.validate_document.issues, report.validate_document.issues
    assert not report.blocking_package_errors
    with zipfile.ZipFile(out) as z:
        first = z.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED
        sec = z.read("Contents/section0.xml").decode()
        assert sec.count("<hp:secPr") == 1
    return [p.text for p in HwpxDocument.open(str(out)).paragraphs]


def test_markers():
    assert detect_marker("□ 추진 배경")[0] == "□"
    assert detect_marker("  ○ 내용")[0] == "○"
    assert detect_marker("Ⅱ. 추진 내용")[0] == "Ⅰ."
    assert detect_marker("12. 항목")[0] == "1."
    assert detect_marker("나. 세부")[0] == "가."
    assert detect_marker("(3) 세부")[0] == "(1)"
    assert detect_marker("2026. 1. 12.") is None
    assert detect_marker("(일시·장소) 서울") is None
    assert number_marker("Ⅰ.", 3) == "Ⅲ." and number_marker("가.", 2) == "나." and number_marker("□", 5) == "□"


def test_profiles():
    ps = profiles()
    assert set(ps) == {"김보고", "이기획", "박간결"}
    kim, lee, park = ps["김보고"].summary, ps["이기획"].summary, ps["박간결"].summary
    assert [lv["label"] for lv in kim["levels"]] == ["□", "○", "-"]
    assert [lv["label"] for lv in lee["levels"]] == ["Ⅰ.", "1.", "가."]
    assert [lv["label"] for lv in park["levels"]] == ["■", "▶", "·"]
    assert kim["body"]["font"] == "휴먼명조" and kim["body"]["size"] == 15
    assert lee["body"]["line"] == 150 and park["body"]["line"] == 130
    assert kim["writing"]["gaejosik_ratio"] > 0.9 and lee["writing"]["gaejosik_ratio"] < 0.7
    assert kim["page"]["margins"]["left"] == 20 and lee["page"]["margins"]["left"] == 25
    assert kim["title_style"]["size"] == 20 and kim["title_style"]["align"] == "CENTER"
    assert kim["tables"]["head_fill"] == "#DCE6F2"


@pytest.mark.parametrize("name", ["김보고", "이기획", "박간결"])
def test_template_opens(name, tmp_path):
    prof = profiles()[name]
    blocks = make_blocks(prof, "template", topic="새 문서")
    lines = texts(render(prof, blocks), tmp_path)
    assert lines[0] == "새 문서"
    first_label = prof.summary["levels"][0]["label"]
    assert any(t.startswith(first_label) or t.startswith("Ⅰ.") for t in lines)


def test_template_numbering_and_styles(tmp_path):
    prof = profiles()["이기획"]
    lines = texts(render(prof, make_blocks(prof, "template")), tmp_path)
    heads = [t for t in lines if t[:2] in ("Ⅰ.", "Ⅱ.", "Ⅲ.")]
    assert heads[:3] == ["Ⅰ. 개요", "Ⅱ. 세부 운영 방안", "Ⅲ. 소요 예산"]
    assert "1. [핵심 내용을 한 줄로 작성]" in lines and "2. [핵심 내용을 한 줄로 작성]" in lines


def test_offline_outline(tmp_path):
    prof = profiles()["박간결"]
    blocks = offline_draft(prof, "주간 업무 요약 (11월 4주차)")
    lines = texts(render(prof, blocks), tmp_path)
    assert lines[0] == "주간 업무 요약 (11월 4주차)"
    assert "■ 완료" in lines


FAKE_DRAFT = {
    "title": "2027년 기술이전 활성화 추진계획",
    "meta": "2027. 1. 5.  기술사업화실",
    "blocks": [
        {"kind": "item", "level": 1, "text": "추진 배경", "rows": []},
        {"kind": "item", "level": 2, "text": "지역 수요기업의 기술 정보 접근성이 낮음", "rows": []},
        {"kind": "item", "level": 3, "text": "비수도권 기업 상담 비중 22%에 그침", "rows": []},
        {"kind": "item", "level": 1, "text": "추진 목표", "rows": []},
        {"kind": "table", "level": 1, "text": "",
         "rows": [["구분", "2026 목표", "2027 목표"], ["이전 건수", "420건", "450건"], ["기술료", "35억 원", "40억 원"]]},
        {"kind": "note", "level": 1, "text": "목표는 이사회 의결 후 확정", "rows": []},
        {"kind": "body", "level": 1, "text": "세부 일정은 별도 보고", "rows": []},
    ],
}


def _sse_transport(captured: dict):
    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        captured["headers"] = dict(request.headers)
        text = json.dumps(FAKE_DRAFT, ensure_ascii=False)
        events = [
            ("message_start", {"type": "message_start", "message": {
                "id": "msg_test", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
                "content": [], "stop_reason": None, "stop_sequence": None,
                "usage": {"input_tokens": 10, "output_tokens": 1}}}),
            ("content_block_start", {"type": "content_block_start", "index": 0,
                                     "content_block": {"type": "text", "text": ""}}),
            ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                     "delta": {"type": "text_delta", "text": text}}),
            ("content_block_stop", {"type": "content_block_stop", "index": 0}),
            ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                               "usage": {"output_tokens": 200}}),
            ("message_stop", {"type": "message_stop"}),
        ]
        body = "".join(f"event: {e}\ndata: {json.dumps(d, ensure_ascii=False)}\n\n" for e, d in events)
        return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})

    return httpx.MockTransport(handler)


def test_draft_with_mock_api(tmp_path):
    prof = profiles()["김보고"]
    captured: dict = {}
    client = anthropic.Anthropic(api_key="test-key", base_url="https://api.anthropic.com",
                                 http_client=httpx.Client(transport=_sse_transport(captured)))
    blocks = draft_with_claude(prof, "2027년 기술이전 활성화 추진계획", "목표 450건", "1쪽", "기술사업화실",
                               client=client)
    body = captured["body"]
    assert body["model"] == "claude-opus-5-5"
    assert body["output_config"]["format"]["schema"] == DRAFT_SCHEMA
    assert body["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in captured["headers"].get("anthropic-beta", "")
    assert "'□' 대제목" in body["messages"][0]["content"]

    lines = texts(render(prof, blocks), tmp_path)
    assert lines[:5] == ["2027년 기술이전 활성화 추진계획", "2027. 1. 5.  기술사업화실", "□ 추진 배경",
                         "○ 지역 수요기업의 기술 정보 접근성이 낮음", "- 비수도권 기업 상담 비중 22%에 그침"]
    assert "※ 목표는 이사회 의결 후 확정" in lines
    with zipfile.ZipFile(tmp_path / "out.hwpx") as z:
        sec = z.read("Contents/section0.xml").decode()
    assert 'rowCnt="3"' in sec and 'colCnt="3"' in sec and "40억 원" in sec


def test_library(tmp_path):
    lib = Library(tmp_path)
    names = lib.load_samples()
    assert len(names) == 3
    prof = lib.profile(names[0])
    assert prof is not None and prof.summary["doc_count"] >= 2
    errs = lib.add_documents(names[0], [tmp_path / "없음.hwp"])
    assert errs and "HWPX" in errs[0]
    lib.set_config(model="claude-opus-5-5")
    assert lib.config()["model"] == "claude-opus-5-5"


def test_block_from_dict():
    b = Block.from_dict({"kind": "item", "level": 0, "text": "가\n나", "rows": []})
    assert b.level == 1 and b.text == "가 나"
