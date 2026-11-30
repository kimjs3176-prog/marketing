"""샘플 문서로 분석 → 템플릿 → 초안(모의 API) 전 과정을 검사한다.

    cd docmaster && python -m pytest -q
"""
from __future__ import annotations

import io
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
    assert report.ok and report.reopen_ok, report
    errors = [i for i in (*report.validate_package.issues, *report.validate_document.issues)
              if (getattr(i, "level", None) or getattr(i, "severity", "error")) != "warning"]          # 원본에서 물려받은 경고는 허용
    assert not errors, errors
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
    errs = lib.add_documents(names[0], [tmp_path / "없음.docx"])
    assert errs and "한글 문서" in errs[0]
    lib.set_config(model="claude-opus-5-5")
    assert lib.config()["model"] == "claude-opus-5-5"


def test_block_from_dict():
    b = Block.from_dict({"kind": "item", "level": 0, "text": "가\n나", "rows": []})
    assert b.level == 1 and b.text == "가 나"


# ---------------------------------------------------------------- 실제 한컴 문서에서 찾은 문제의 회귀 테스트
def test_government_markers_and_title_skip():
    assert detect_marker(" ㅇ 이번 기념식은")[0] == "ㅇ"          # 공공기관 2수준 기호 (한글 자모)
    assert detect_marker("ㅇㅇ초등학교") is None                    # 띄어쓰기 없으면 기호 아님
    assert detect_marker("￭ 국가안전시스템")[0] == "￭"
    assert detect_marker("-1.5배 감소") is None
    from docmaster.analyzer import TITLE_SKIP
    assert TITLE_SKIP.match("2025. 1.") and TITLE_SKIP.match("1") and TITLE_SKIP.match("2026년 3월")
    assert not TITLE_SKIP.match("2026년 기술이전 추진계획")


def _two_section_copy(src: Path, dst: Path) -> None:
    """앞에 짧은 표지 구역을 붙여 '본문이 section1' 인 문서를 만든다."""
    import re as _re
    with zipfile.ZipFile(src) as z:
        files = {n: z.read(n) for n in z.namelist()}
    body = files["Contents/section0.xml"]
    cover = _re.sub(rb"(<hp:t>)[^<]{3,}(</hp:t>)", rb"\1x\2", body)    # 글을 거의 지운 표지
    files["Contents/section1.xml"] = body
    files["Contents/section0.xml"] = cover
    hpf = files["Contents/content.hpf"].decode()
    hpf = hpf.replace('<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>',
                      '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>'
                      '<opf:item id="section1" href="Contents/section1.xml" media-type="application/xml"/>')
    hpf = hpf.replace('<opf:itemref idref="section0" linear="yes"/>',
                      '<opf:itemref idref="section0" linear="yes"/><opf:itemref idref="section1" linear="yes"/>')
    files["Contents/content.hpf"] = hpf.encode()
    with zipfile.ZipFile(dst, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), files.pop("mimetype"), compress_type=zipfile.ZIP_STORED)
        for n, d in files.items():
            z.writestr(n, d, compress_type=zipfile.ZIP_DEFLATED)


def test_main_section_becomes_section0(tmp_path):
    src = sorted(SAMPLES.glob("김보고_*.hwpx"))[0]
    two = tmp_path / "two.hwpx"
    _two_section_copy(src, two)
    d = analyze_document(two)
    assert d.section == "Contents/section1.xml" and [lv["label"] for lv in d.levels] == ["□", "○", "-"]
    prof = EmployeeProfile.build("김보고", [d])
    data = render(prof, make_blocks(prof, "template"))
    texts(data, tmp_path)                                   # python-hwpx 검증 통과
    with zipfile.ZipFile(tmp_path / "out.hwpx") as z:
        names = z.namelist()
        hpf = z.read("Contents/content.hpf").decode()
    assert "Contents/section0.xml" in names and "Contents/section1.xml" not in names
    assert 'id="section0" href="Contents/section0.xml"' in hpf and 'idref="section0"' in hpf


def test_preview_text_follows_body(tmp_path):
    prof = profiles()["박간결"]
    with zipfile.ZipFile(io.BytesIO(render(prof, make_blocks(prof, "template", topic="표로 시작하지 않는 문서")))) as z:
        prv = z.read("Preview/PrvText.txt").decode()
        sec = z.read("Contents/section0.xml").decode()
    assert prv.startswith("표로 시작하지 않는 문서") and "이슈" in prv     # 표 머리행 글도 미리보기에 들어간다
    assert "linesegarray" not in sec


REAL = Path.home() / ".claude" / "skills" / "hwpx" / "assets"


@pytest.mark.skipif(not list(REAL.glob("*.hwpx")) if REAL.exists() else True,
                    reason="실제 한컴 문서 표본(hwpx 스킬 assets)이 없음")
@pytest.mark.parametrize("path", sorted(REAL.glob("*.hwpx")) if REAL.exists() else [], ids=lambda p: p.stem)
def test_real_hancom_documents(path, tmp_path):
    d = analyze_document(path)
    prof = EmployeeProfile.build("real", [d])
    texts(render(prof, make_blocks(prof, "template")), tmp_path)
    texts(render(prof, offline_draft(prof, "시험 문서")), tmp_path)


# ---------------------------------------------------------------- 표 고도화
GROUP_TABLE = {"kind": "table", "level": 1, "text": "(단위: 건)", "rows": [
    ["구분", "세부 분야", "2025 실적", "2026 목표"],
    ["농업과학원", "가공·안전", "132건", "140건"],
    ["농업과학원", "디지털 품질", "58건", "70건"],
    ["축산과학원", "사료·영양", "96건", "100건"],
    ["합계", "", "286건", "310건"]]}


def _table_xml(name: str, tmp_path) -> tuple[str, str, list[str]]:
    from docmaster.drafter import blocks_from_json
    prof = profiles()[name]
    blocks = blocks_from_json({"title": "표 시험", "meta": "", "blocks": [GROUP_TABLE]})
    lines = texts(render(prof, blocks), tmp_path)
    with zipfile.ZipFile(tmp_path / "out.hwpx") as z:
        return z.read("Contents/section0.xml").decode(), z.read("Contents/header.xml").decode(), lines


@pytest.mark.parametrize("name", ["김보고", "이기획", "박간결"])
def test_table_merge_widths_alignment(name, tmp_path):
    import re
    from lxml import etree
    sec, header, lines = _table_xml(name, tmp_path)
    assert "(단위: 건)" in lines                                     # 단위 줄
    root = etree.fromstring(sec.encode())
    ns = {"hp": "http://www.hancom.co.kr/hwpml/2011/paragraph"}
    tbl = root.find(".//hp:tbl", ns)
    assert tbl.get("rowCnt") == "5" and tbl.get("colCnt") == "4"
    trs = tbl.findall("hp:tr", ns)
    assert [len(tr.findall("hp:tc", ns)) for tr in trs] == [4, 4, 3, 4, 3]  # 병합으로 빠진 칸
    spans = [(tc.find("hp:cellSpan", ns).get("rowSpan"), tc.find("hp:cellSpan", ns).get("colSpan"))
             for tc in tbl.iter("{%s}tc" % ns["hp"])]
    assert ("2", "1") in spans and ("1", "2") in spans               # 농업과학원 세로 병합, 합계 가로 병합
    widths = [int(tc.find("hp:cellSz", ns).get("width")) for tc in trs[0].findall("hp:tc", ns)]
    assert sum(widths) == int(tbl.find("hp:sz", ns).get("width"))     # 표 폭 유지
    assert len(set(widths)) > 1                                       # 내용 길이에 따라 열 너비가 다르다
    # 숫자 칸은 오른쪽 정렬 문단모양, 합계 행은 굵게
    para_align = dict(re.findall(r'<hh:paraPr id="(\d+)".*?<hh:align horizontal="(\w+)"', header, re.S))
    num_p = trs[1].findall("hp:tc", ns)[2].find(".//hp:p", ns)
    assert para_align[num_p.get("paraPrIDRef")] == "RIGHT"
    total_run = trs[4].findall("hp:tc", ns)[1].find(".//hp:run", ns)
    bold_ids = set(re.findall(r'<hh:charPr id="(\d+)"(?:(?!</hh:charPr>).)*<hh:bold/>', header, re.S))
    assert total_run.get("charPrIDRef") in bold_ids


def test_column_widths_and_number_regex():
    from docmaster.composer import NUM_RE, TOTAL_RE, column_widths
    w = column_widths([["구분", "주요 내용"], ["1단계", "수요기업 발굴 및 과학원별 유망기술 10선 선정"]], 40000)
    assert sum(w) == 40000 and w[1] > w[0] * 2
    for ok in ["420건", "35억 원", "+3.2%p", "1,240", "△12건", "31.2억 원"]:
        assert NUM_RE.match(ok), ok
    for no in ["2027. 3. ~ 12.", "1단계", "가공·안전", "4억 2천만 원"]:
        assert not NUM_RE.match(no), no
    assert TOTAL_RE.match("합 계") and TOTAL_RE.match("소계") and not TOTAL_RE.match("합계 금액 산정")


# ---------------------------------------------------------------- 까다로운 가상 문서 (tools/make_stress_docs.py)
def _stress(tmp_path_factory) -> dict[str, EmployeeProfile]:
    import importlib.util
    spec = importlib.util.spec_from_file_location("make_stress_docs",
                                                  Path(__file__).resolve().parent.parent / "tools" / "make_stress_docs.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = tmp_path_factory.mktemp("stress")
    groups: dict[str, list] = {}
    for f in mod.build_all(out):
        d = analyze_document(f)
        groups.setdefault(d.creator, []).append(d)
    return {n: EmployeeProfile.build(n, ds) for n, ds in groups.items()}


@pytest.fixture(scope="module")
def stress(tmp_path_factory):
    return _stress(tmp_path_factory)


def test_stress_report_style(stress, tmp_path):
    from docmaster.drafter import blocks_from_json
    prof = stress["최정리"]
    d = prof.representative
    roles = [p.role for p in d.paragraphs]
    assert roles[0] == "table" and "unit" in roles and d.title_style["in_table"]
    assert [lv["label"] for lv in d.levels] == ["□", "ㅇ", "-"] and d.body["align"] == "JUSTIFY"
    lines = texts(render(prof, blocks_from_json({"title": "새 계획", "meta": "2026. 12. 3.  팀", "blocks": [
        {"kind": "item", "level": 1, "text": "목표", "rows": []},
        {"kind": "table", "level": 1, "text": "(단위: 건)", "rows": [["구분", "값"], ["가", "1건"], ["나", "2건"]]}]})), tmp_path)
    with zipfile.ZipFile(tmp_path / "out.hwpx") as z:
        sec = z.read("Contents/section0.xml").decode()
    assert "담당" in sec and "원장" in sec                      # 첫 문단 결재란 보존
    assert sec.count("<hp:tbl ") == 3                           # 결재란 + 제목 상자 + 새 표
    assert "(단위: 건)" in lines and "새 계획" in sec


def test_stress_official_letter(stress, tmp_path):
    from docmaster.composer import frame_blocks
    from docmaster.drafter import blocks_from_json
    prof = stress["정공문"]
    d = prof.representative
    assert [lv["label"] for lv in d.levels] == ["1.", "가.", "1)", "가)"]
    roles = [p.role for p in d.paragraphs]
    assert "org" in roles and roles.count("label") >= 3 and roles[-1] == "sign"
    assert d.title == "2027년 기술이전 설명회 참가 안내"
    blocks = frame_blocks(d, blocks_from_json({"title": "새 공문 제목", "meta": "", "blocks": [
        {"kind": "item", "level": 1, "text": "안내 드립니다.", "rows": []},
        {"kind": "table", "level": 1, "text": "", "rows": [["구분", "기한"], ["신청서", "4. 10."]]}]}))
    lines = texts(render(prof, blocks), tmp_path)
    assert lines[0].replace(" ", "") == "가상농업진흥원"
    assert any(l.startswith("수신") and "[수신처]" in l for l in lines)
    assert any(l.startswith("제목") and l.endswith("새 공문 제목") for l in lines)
    assert lines[-1] == "가상농업진흥원장" and not any("|" in l for l in lines)   # 표는 다른 문서 표를 본떠 표로
    with zipfile.ZipFile(tmp_path / "out.hwpx") as z:
        assert "<hp:tbl " in z.read("Contents/section0.xml").decode()


def test_stress_meeting_minutes(stress, tmp_path):
    prof = stress["한회의"]
    d = prof.representative
    assert d.section == "Contents/section1.xml"                       # 표지 구역 건너뜀
    assert [lv["label"] for lv in d.levels] == ["자동번호1", "자동번호2"]
    assert d.writing["gaejosik_ratio"] < 0.3                          # 서술식
    assert any(p.table and p.table["label_col"] for p in d.paragraphs)
    texts(render(prof, make_blocks(prof, "template")), tmp_path)
    with zipfile.ZipFile(tmp_path / "out.hwpx") as z:
        sec = z.read("Contents/section0.xml").decode()
    import re
    assert {"일시", "장소", "참석"} <= set(re.findall(r"<hp:t>([^<]*)</hp:t>", sec))   # 항목 라벨은 남는다
    w = [int(x) for x in re.findall(r'<hp:cellSz width="(\d+)"', sec)[:2]]
    assert w[1] > w[0] * 3                                            # 원본 1:4 비율 유지


def test_basic_table_when_no_table_in_docs(tmp_path):
    from docmaster.drafter import blocks_from_json
    d = analyze_document(sorted(SAMPLES.glob("김보고_직무발명*.hwpx"))[0])
    assert not any(p.role == "table" for p in d.paragraphs)
    prof = EmployeeProfile.build("김보고", [d])
    lines = texts(render(prof, blocks_from_json({"title": "표", "meta": "", "blocks": [
        {"kind": "table", "level": 1, "text": "", "rows": [["구분", "값"], ["가", "1건"], ["합계", "1건"]]}]})), tmp_path)
    with zipfile.ZipFile(tmp_path / "out.hwpx") as z:
        sec = z.read("Contents/section0.xml").decode()
    assert 'rowCnt="3"' in sec and "|" not in "".join(lines)


# ---------------------------------------------------------------- HWP 직접 넣기
def test_hwp_input_roundtrip(tmp_path):
    from hwpx.hwp5.writer import write_hwp5
    from docmaster.hwpxio import HwpxPackage
    src = sorted(SAMPLES.glob("이기획_*.hwpx"))[0]
    with zipfile.ZipFile(src) as z:
        hwp = write_hwp5({n: z.read(n) for n in z.namelist()})
    assert hwp[:4] == b"\xd0\xcf\x11\xe0"                       # HWP 5.0 (OLE) 파일
    f = tmp_path / "기획안.hwp"
    f.write_bytes(hwp)
    a, b = analyze_document(src), analyze_document(f)
    assert [lv["label"] for lv in a.levels] == [lv["label"] for lv in b.levels]
    assert (a.title, a.body["font"], a.body["size"]) == (b.title, b.body["font"], b.body["size"])
    lib = Library(tmp_path / "lib")
    assert lib.add_documents("이기획", [f]) == []
    assert [p.name for p in lib.documents("이기획")] == ["기획안.hwpx"]     # HWPX 로 바꿔 보관
    assert HwpxPackage.open(lib.documents("이기획")[0]).files["mimetype"].startswith(b"application/hwp")
    texts(render(lib.profile("이기획"), make_blocks(lib.profile("이기획"), "template")), tmp_path)
    bad = tmp_path / "깨짐.hwp"
    bad.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600)
    errs = lib.add_documents("이기획", [bad])
    assert errs and "깨짐.hwp" in errs[0]


# ---------------------------------------------------------------- 핵심어 강조
def test_emphasis_habit_and_rendering(stress, tmp_path):
    import re
    from docmaster.drafter import blocks_from_json, style_brief
    prof = stress["최정리"]
    lv2 = prof.representative.levels[1]
    assert lv2["emphasis"] >= 0.5 and lv2["emph_lead"] >= 0.5 and "(장비 지원)" in " ".join(
        lv for d in prof.docs for l in d.levels for lv in l["emph_examples"])
    assert "강조" in style_brief(prof)
    texts(render(prof, blocks_from_json({"title": "강조", "meta": "", "blocks": [
        {"kind": "item", "level": 2, "text": "**(판로 지원)** 상세페이지 제작 지원", "rows": []},
        {"kind": "item", "level": 2, "text": "강조 없는 문장", "rows": []},
        {"kind": "table", "level": 1, "text": "", "rows": [["**구분**", "값"], ["가", "1건"]]}]})), tmp_path)
    with zipfile.ZipFile(tmp_path / "out.hwpx") as z:
        sec, head = z.read("Contents/section0.xml").decode(), z.read("Contents/header.xml").decode()
    bold = set(re.findall(r'<hh:charPr id="(\d+)"(?:(?!</hh:charPr>).)*<hh:bold/>', head, re.S))
    runs = dict((t, c) for c, t in re.findall(r'<hp:run charPrIDRef="(\d+)"><hp:t>([^<]+)</hp:t>', sec))
    assert runs["(판로 지원)"] in bold and runs[" 상세페이지 제작 지원"] not in bold
    assert runs["강조 없는 문장"] not in bold
    assert "**" not in sec
    # 템플릿: 강조 습관이 있는 수준에만 굵은 [핵심어] 자리
    tb = make_blocks(prof, "template")
    assert any(b.text.startswith("**[핵심어]**") and b.level == 2 for b in tb)
    assert not any("[핵심어]" in b.text and b.level != 2 for b in tb)


# ---------------------------------------------------------------- 요청 사실 누락 검사
def test_extract_and_missing_facts():
    from docmaster.composer import Block
    from docmaster.facts import extract_facts, missing_facts
    req = "목표 450건, 기술료 40억 원. 2027. 3. 15.(월) 14:00 「농업기술 박람회」 개최, 예산 2억원, 만족도 4.6점, +3.2%p, 1단계"
    assert extract_facts(req) == ["450건", "40억 원", "2027. 3. 15.", "14:00", "농업기술 박람회", "2억원", "4.6점", "+3.2%p"]
    blocks = [Block("item", "목표 450 건, 기술료 40억원"), Block("table", rows=[["일시", "2027. 3. 15. 14:00"]]),
              Block("item", "**농업기술 박람회** 개최")]
    assert missing_facts(req, blocks) == ["2억원", "4.6점", "+3.2%p"]


def test_draft_retry_when_facts_missing(tmp_path):
    prof = profiles()["김보고"]
    first = {"title": "계획", "meta": "", "blocks": [{"kind": "item", "level": 1, "text": "목표", "rows": []},
                                                    {"kind": "item", "level": 2, "text": "계약 확대", "rows": []}]}
    second = {"title": "계획", "meta": "", "blocks": [{"kind": "item", "level": 1, "text": "목표", "rows": []},
                                                     {"kind": "item", "level": 2, "text": "계약 450건 달성", "rows": []}]}
    sent = []

    def handler(request):
        body = json.loads(request.content)
        sent.append(body["messages"][0]["content"])
        draft = first if len(sent) == 1 else second
        text = json.dumps(draft, ensure_ascii=False)
        ev = [("message_start", {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant",
               "model": "claude-opus-5-5", "content": [], "stop_reason": None, "stop_sequence": None,
               "usage": {"input_tokens": 1, "output_tokens": 1}}}),
              ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
              ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}}),
              ("content_block_stop", {"type": "content_block_stop", "index": 0}),
              ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                                 "usage": {"output_tokens": 5}}),
              ("message_stop", {"type": "message_stop"})]
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              content="".join(f"event: {e}\ndata: {json.dumps(d, ensure_ascii=False)}\n\n" for e, d in ev).encode())

    client = anthropic.Anthropic(api_key="k", base_url="https://api.anthropic.com",
                                 http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    blocks = make_blocks(prof, "draft", topic="계획", request="계약 450건 달성", client=client)
    assert len(sent) == 2 and "[반드시 반영]" in sent[1] and "450건" in sent[1]
    assert any("450건" in b.text for b in blocks)


# ---------------------------------------------------------------- 쪽 나눔 습관 · 그림 자리
def _section_xml(tmp_path) -> str:
    with zipfile.ZipFile(tmp_path / "out.hwpx") as z:
        return z.read("Contents/section0.xml").decode()


def test_page_break_habit(stress, tmp_path):
    from docmaster.drafter import blocks_from_json
    han = stress["한회의"]
    assert han.representative.page_breaks["L1"] == 1.0 and han.summary["l1_newpage"] == 1.0
    tb = make_blocks(han, "template")
    assert sum(b.page_break for b in tb) == 2
    texts(render(han, tb), tmp_path)
    assert _section_xml(tmp_path).count('pageBreak="1"') == 2
    draft = blocks_from_json({"title": "회의", "meta": "", "blocks": [
        {"kind": "item", "level": 1, "text": f"장 {i}", "rows": []} for i in range(3)]})
    texts(render(han, draft), tmp_path)
    assert _section_xml(tmp_path).count('pageBreak="1"') == 2          # 첫 대제목 빼고 새 쪽
    kim = profiles()["김보고"]                                           # 습관 없는 직원은 쪽 나눔 없음
    texts(render(kim, draft), tmp_path)
    assert 'pageBreak="1"' not in _section_xml(tmp_path)


def test_figure_placeholders(stress, tmp_path):
    import re
    from docmaster.drafter import blocks_from_json
    choi = stress["최정리"]
    d = next(d for d in choi.docs if d.stats["figures"])
    fig = next(p for p in d.paragraphs if p.role == "figure")
    assert fig.figure["kind"] == "pic" and abs(fig.figure["w"] / 283.46 - 120) < 1
    assert any(p.role == "caption" for p in d.paragraphs)
    tb = make_blocks(choi, "template", base=d)
    assert any(b.kind == "figure" and "120×68mm" in b.text for b in tb) and any(b.kind == "caption" for b in tb)
    lines = texts(render(choi, tb, d), tmp_path)
    sec = _section_xml(tmp_path)
    assert "<hp:pic" not in sec and "BinData" not in "".join(zipfile.ZipFile(tmp_path / "out.hwpx").namelist())
    assert "<그림 1> [그림 제목]" in lines
    i = sec.find("[그림·도표 자리")
    box = sec[sec.rfind("<hp:tbl ", 0, i):sec.find("</hp:tbl>", i)]
    w, h = map(int, re.search(r'<hp:cellSz width="(\d+)" height="(\d+)"', box).groups())
    assert abs(w / 283.46 - 120) < 1 and abs(h / 283.46 - 68) < 1
    # AI 초안의 그림: 설명 줄 습관이 있으면 '<그림 n> 제목' 이 붙는다
    lines = texts(render(choi, blocks_from_json({"title": "그림", "meta": "", "blocks": [
        {"kind": "figure", "level": 1, "text": "추진체계도: 진흥원 → 농가", "rows": []}]}), d), tmp_path)
    assert "<그림 1> 추진체계도" in lines and "[그림] 추진체계도: 진흥원 → 농가" in _section_xml(tmp_path)


# ---------------------------------------------------------------- 분량 맞추기 · 여러 문서 문체
def test_page_estimate_matches_hwpx_layout(stress):
    from hwpx.layout.pages import estimate_pages as hwpx_pages
    from docmaster.layout import estimate_pages, length_feedback
    from docmaster.service import measure_pages
    import math
    for d in profiles()["김보고"].docs + stress["최정리"].docs:
        blocks = make_blocks(EmployeeProfile.build("x", [d]), "template", base=d)
        assert estimate_pages(d, blocks) > 0
    kim = profiles()["김보고"]
    for d in kim.docs:                                       # 원본 1쪽 문서들
        assert hwpx_pages(d.path).pages == 1
    long = [Block("item", "기술이전 활성화를 위한 세부 과제를 추진하고 성과를 점검함 " * 3, level=2) for _ in range(40)]
    pages = measure_pages(kim, long)
    assert pages > 2 and math.ceil(pages) == hwpx_pages(render(kim, long)).pages
    assert length_feedback(pages, "1쪽").startswith("[분량 조정]") and "줄여" in length_feedback(pages, "1쪽")
    assert length_feedback(0.9, "1쪽") is None and length_feedback(5.0, "3쪽 이상") is None
    assert "보강" in length_feedback(0.3, "2쪽")


def test_draft_retry_for_length(tmp_path):
    prof = profiles()["김보고"]
    long_draft = {"title": "계획", "meta": "", "blocks": [
        {"kind": "item", "level": 2, "text": "세부 과제를 단계적으로 추진하고 분기마다 성과를 점검함 " * 3, "rows": []}
        for _ in range(30)]}
    short_draft = {"title": "계획", "meta": "", "blocks": [
        {"kind": "item", "level": 1, "text": "목표", "rows": []},
        {"kind": "item", "level": 2, "text": "세부 과제를 단계적으로 추진함", "rows": []}]}
    sent = []

    def handler(request):
        sent.append(json.loads(request.content)["messages"][0]["content"])
        text = json.dumps(long_draft if len(sent) == 1 else short_draft, ensure_ascii=False)
        ev = [("message_start", {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant",
               "model": "claude-opus-5-5", "content": [], "stop_reason": None, "stop_sequence": None,
               "usage": {"input_tokens": 1, "output_tokens": 1}}}),
              ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
              ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}}),
              ("content_block_stop", {"type": "content_block_stop", "index": 0}),
              ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                                 "usage": {"output_tokens": 5}}),
              ("message_stop", {"type": "message_stop"})]
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              content="".join(f"event: {e}\ndata: {json.dumps(d, ensure_ascii=False)}\n\n" for e, d in ev).encode())

    client = anthropic.Anthropic(api_key="k", base_url="https://api.anthropic.com",
                                 http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    blocks = make_blocks(prof, "draft", topic="계획", length="반 쪽", client=client)
    assert len(sent) == 2 and "[분량 조정]" in sent[1] and "반 쪽" in sent[1]
    assert len(blocks) < 10                                   # 줄인 초안을 골랐다


def test_style_brief_uses_all_documents():
    from docmaster.drafter import style_brief
    prof = profiles()["김보고"]
    lv2 = next(lv for lv in prof.summary["levels"] if lv["key"] == "○")
    sources = {d.path for d in prof.docs for ex in lv2["examples"][:3] for l in d.levels if ex in l["examples"]}
    assert len(sources) >= 2                                   # 예시가 여러 문서에서 온다
    assert "수요기업" in prof.summary["phrases"]                 # 여러 문서에 되풀이되는 낱말
    brief = style_brief(prof)
    assert "[자주 쓰는 표현]" in brief and "수요기업" in brief
    assert "[자주 쓰는 표현]" not in style_brief(prof, include_examples=False)   # 예시 보내기 끄면 문서 글은 안 감


# ---------------------------------------------------------------- 공문서 표기 점검 · 저장 전 고치기
def test_lint_rules_and_fixes():
    from docmaster.composer import Block
    from docmaster.lint import apply_fixes, lint_blocks
    cases = {
        "설명회는 2027.3.5 오후 2시 30분에 개최함": "설명회는 2027. 3. 5. 14:30에 개최함",
        "기한: 2025년 1월 6일 13 : 20까지": "기한: 2025. 1. 6. 13:20까지",
        "일시: 2025. 1. 6(월). 9:00-12:00": "일시: 2025. 1. 6.(월) 09:00-12:00",
        "예산 345천원 및 12000원 집행": "예산 345,000원 및 12,000원 집행",
        "MOU 체결": "업무 협약(MOU) 체결",
        "13:00시 시작": "13:00 시작",
        "붙임: 신청서 1부.": "붙임  신청서 1부.",
    }
    blocks = [Block("item", k, 2) for k in cases]
    fixed, n = apply_fixes(blocks, lint_blocks(blocks))
    assert [b.text for b in fixed] == list(cases.values()) and n >= 10
    ok = [Block("item", "2026. 9. 9.(수) 14:00, 서울성암아트홀"), Block("item", "총 4억 2천만 원, 2,000원"),
          Block("item", "11/20 완료 목표"), Block("table", rows=[["일시", "2026. 3. 5."]])]
    assert lint_blocks(ok) == []                                   # 바른 표기는 잡지 않는다
    tb = [Block("table", rows=[["금액", "5000원"]])]
    assert apply_fixes(tb, lint_blocks(tb))[0][0].rows == [["금액", "5,000원"]]
    letter = [Block("org"), Block("label", "[수신처]", name="수신"), Block("item", "안내합니다.", 1),
              Block("label", "참가 신청서 1부.", name="붙임")]
    iss = lint_blocks(letter)
    assert [i.rule for i in iss] == ["끝 표시"] and apply_fixes(letter, iss)[0][3].text.endswith("1부.  끝.")
    assert [i.rule for i in lint_blocks([Block("item", "기술이전 활성화를 위해 노력합니다.", 2)], 0.9)] == ["문체"]
    assert [i.rule for i in lint_blocks([Block("item", "기술이전 활성화를 위해 노력함", 2)], 0.1)] == ["문체"]
    assert [i.rule for i in lint_blocks([Block("item", "(괄호가 열리기만 함", 2)])] == ["괄호"]


def test_edit_rows_roundtrip_and_sections():
    from docmaster.composer import Block
    from docmaster.editmodel import Row, block_to_row, row_to_block, section_range
    blocks = [Block("title", "제목"), Block("item", "배경", 1), Block("item", "**핵심** 내용", 2),
              Block("table", "(단위: 건)", rows=[["구분", "값"], ["가", "1건"]]),
              Block("figure", "체계도", size=(30000, 17000)), Block("item", "계획", 1, page_break=True),
              Block("item", "세부", 2), Block("label", "[붙임 문서명] 1부.  끝.", name="붙임"), Block("sign")]
    back = [row_to_block(block_to_row(b)) for b in blocks]
    assert [(b.kind, b.text, b.level, b.rows, b.page_break, b.name, b.size) for b in back] == \
           [(b.kind, b.text, b.level, b.rows, b.page_break, b.name, b.size) for b in blocks]
    edited = row_to_block(Row("table", 1, "구분 | 값\n가 | 1건\n나 | 2건", False, blocks[3]))
    assert edited.rows[-1] == ["나", "2건"] and edited.text == "(단위: 건)"
    assert section_range(blocks, 2) == (1, 5) and section_range(blocks, 6) == (5, 7)   # 붙임·발신명의는 장 밖
    assert section_range(blocks, 0) == (0, 1)


def test_rewrite_part_with_mock_api():
    from docmaster.composer import Block
    from docmaster.drafter import rewrite_part
    prof = profiles()["김보고"]
    new = {"title": "계획", "meta": "", "blocks": [{"kind": "item", "level": 1, "text": "추진 배경", "rows": []},
                                                   {"kind": "item", "level": 2, "text": "새로 쓴 핵심 내용", "rows": []}]}
    sent = []

    def handler(request):
        sent.append(json.loads(request.content)["messages"][0]["content"])
        text = json.dumps(new, ensure_ascii=False)
        ev = [("message_start", {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant",
               "model": "claude-opus-5-5", "content": [], "stop_reason": None, "stop_sequence": None,
               "usage": {"input_tokens": 1, "output_tokens": 1}}}),
              ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
              ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}}),
              ("content_block_stop", {"type": "content_block_stop", "index": 0}),
              ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                                 "usage": {"output_tokens": 5}}),
              ("message_stop", {"type": "message_stop"})]
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              content="".join(f"event: {e}\ndata: {json.dumps(d, ensure_ascii=False)}\n\n" for e, d in ev).encode())

    client = anthropic.Anthropic(api_key="k", base_url="https://api.anthropic.com",
                                 http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    blocks = [Block("title", "계획"), Block("item", "추진 배경", 1), Block("item", "옛 내용", 2),
              Block("item", "향후 계획", 1, page_break=True)]
    out = rewrite_part(prof, blocks, 1, 3, "더 짧게", client=client)
    assert [b.text for b in out] == ["추진 배경", "새로 쓴 핵심 내용"]
    assert "[2]~[3]" in sent[0] and "더 짧게" in sent[0] and "[3] (항목 2수준) 옛 내용" in sent[0]


# ---------------------------------------------------------------- 팀 공유 · API 키 보관 · 각주
def test_pack_export_import_and_library_dir(tmp_path):
    from docmaster.store import read_pack
    a = Library(tmp_path / "a")
    a.add_documents("김보고", sorted(SAMPLES.glob("김보고_*.hwpx")))
    pack = a.export_pack("김보고", tmp_path / "김보고")                  # 확장자 자동
    assert pack.suffix == ".dmpack"
    files, manifest = read_pack(pack)
    assert manifest["employee"] == "김보고" and len(files) == 3 and manifest["summary"]["doc_count"] == 3
    b = Library(tmp_path / "b")
    who, errs = b.import_pack(pack)
    assert (who, errs) == ("김보고", []) and len(b.documents("김보고")) == 3
    assert b.import_pack(pack)[1] == [] and len(b.documents("김보고")) == 3   # 다시 넣어도 중복 없음
    # 팀 공유 폴더: 보관함만 옮기고 개인 설정(config.json)은 이 PC에
    shared = tmp_path / "공유드라이브" / "문서의달인"
    b.set_library_dir(shared)
    assert b.employees() == [] and (b.home / "config.json").exists()
    b.import_pack(pack)
    assert (shared / "김보고").is_dir() and Library(tmp_path / "b").emp_dir == shared   # 다시 열어도 유지
    b.set_library_dir(None)
    assert b.emp_dir == b.home / "employees" and b.employees() == ["김보고"]


def test_pack_rejects_unsafe_entries(tmp_path):
    from docmaster.store import read_pack
    bad = tmp_path / "bad.dmpack"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": "docmaster-pack", "employee": "../../밖"}))
        z.writestr("../../evil.hwpx", b"x")
        z.writestr("docs/../../evil2.hwpx", b"x")
        z.writestr("docs/script.exe", b"x")
        z.writestr("docs/정상.hwpx", (SAMPLES / sorted(p.name for p in SAMPLES.glob("김보고_*.hwpx"))[0]).read_bytes())
    files, _ = read_pack(bad)
    assert list(files) == ["정상.hwpx"]
    lib = Library(tmp_path / "lib")
    who, errs = lib.import_pack(bad)
    assert "/" not in who and ".." not in who and errs == []
    assert all(p.resolve().is_relative_to(lib.emp_dir.resolve()) for p in lib.emp_dir.rglob("*"))
    notpack = tmp_path / "x.dmpack"
    notpack.write_bytes(b"not zip")
    with pytest.raises(ValueError):
        read_pack(notpack)


def test_api_key_store_and_migration(tmp_path, monkeypatch):
    import keyring
    import keyring.backend
    from keyring.backends import fail
    from docmaster import keystore

    class Mem(keyring.backend.KeyringBackend):
        priority = 1

        def __init__(self):
            self.d = {}

        def set_password(self, s, u, p):
            self.d[(s, u)] = p

        def get_password(self, s, u):
            return self.d.get((s, u))

        def delete_password(self, s, u):
            self.d.pop((s, u), None)

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    old = keyring.get_keyring()
    try:
        keyring.set_keyring(fail.Keyring())                     # 안전한 저장소가 없는 PC
        lib = Library(tmp_path)
        assert keystore.set_api_key(lib, "sk-ant-old") == "설정 파일" and lib.config()["api_key"] == "sk-ant-old"
        mem = Mem()
        keyring.set_keyring(mem)                                # 저장소가 생기면 옮기고 파일에서 지운다
        assert keystore.migrate(lib) and "api_key" not in lib.config()
        assert keystore.get_api_key(lib) == "sk-ant-old" and mem.d[(keystore.SERVICE, keystore.ACCOUNT)] == "sk-ant-old"
        assert keystore.set_api_key(lib, "sk-ant-new") != "설정 파일" and keystore.get_api_key(lib) == "sk-ant-new"
        assert "sk-ant" not in (tmp_path / "config.json").read_text(encoding="utf-8")
        keystore.set_api_key(lib, "")                            # 지우기
        assert keystore.get_api_key(lib) is None
    finally:
        keyring.set_keyring(old)


def test_footnotes(stress, tmp_path):
    import re
    from docmaster.drafter import blocks_from_json
    choi = stress["최정리"]
    d = next(d for d in choi.docs if d.stats["footnotes"])
    assert any(p.footnotes for p in d.paragraphs) and choi.summary["footnotes"]["per_doc"] == 0.5
    assert any("[^(각주 내용)]" in b.text for b in make_blocks(choi, "template", base=d))
    draft = blocks_from_json({"title": "각주", "meta": "", "blocks": [
        {"kind": "item", "level": 2, "text": "**수료율 80%**[^출석률 80% 이상 비율] 달성[^2027년 기준]", "rows": []},
        {"kind": "table", "level": 1, "text": "", "rows": [["구분[^표 안 각주는 뺌]", "값"], ["가", "1건"]]}]})
    for prof, base in [(choi, d), (profiles()["김보고"], None)]:      # 각주 원형이 있는 직원 / 없는 직원
        texts(render(prof, draft, base), tmp_path)
        sec = _section_xml(tmp_path)
        assert re.findall(r'<hp:footNote number="(\d+)"', sec) == ["1", "2"]
        assert "출석률 80% 이상 비율" in sec and "[^" not in sec and "표 안 각주는 뺌" not in sec
        before = re.sub(r"<[^>]+>", "", re.sub(r"<hp:secPr.*?</hp:secPr>", "", sec[:sec.find('<hp:footNote number="1"')], flags=re.S))
        assert before.endswith("수료율 80%")                              # 각주는 그 낱말 바로 뒤
