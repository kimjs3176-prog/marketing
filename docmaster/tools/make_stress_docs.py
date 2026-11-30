#!/usr/bin/env python3
"""문서의달인 스트레스 시험용 가상 문서 생성기.

실제 공공기관 문서에 흔한 까다로운 요소를 일부러 넣은 가상 직원 3명의 HWPX 를 만든다.
  최정리(보고서형): 첫 문단 결재란 표, 색 바탕 제목 상자(1칸 표), □/ㅇ/-/※, 단위 줄, 병합·합계 표, 머리말·쪽 번호
  정공문(공문형)  : 수신·제목 줄, 1./가./1)/가) 4단계, 붙임, 발신명의
  한회의(회의록형): 표지 구역 + 본문 구역, 항목|내용 2열 표(첫 열 음영), 한글 자동 번호 문단, 서술식

기관·인물·수치는 모두 가상이다.

    python3 tools/make_stress_docs.py <출력폴더>
"""
from __future__ import annotations

import copy
import importlib.util
import io
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

_spec = importlib.util.spec_from_file_location("make_samples", Path(__file__).with_name("make_samples.py"))
ms = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ms)
HP, HH, HC, NS, MM = ms.HP, ms.HH, ms.HC, ms.NS, ms.MM
DECL = b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'


class StressBuilder(ms.Builder):
    def __init__(self, skel, emp):
        super().__init__(skel, emp)
        # 한글 자동 번호 문단: paraPr 의 heading 을 NUMBER 로
        for name, (typ, level) in emp.get("heading", {}).items():
            pp = next(p for p in self.header.iterfind(".//hh:paraPr", NS) if p.get("id") == str(self.ps_ids[name]))
            hd = pp.find("hh:heading", NS)
            hd.set("type", typ)
            hd.set("idRef", "1")
            hd.set("level", str(level))
        # 추가 바탕색 테두리 (제목 상자·라벨 열)
        fills = self.header.find(".//hh:borderFills", NS)
        self.bf_extra = {}
        for key, color in emp.get("fills", {}).items():
            b = copy.deepcopy(fills.find(f"hh:borderFill[@id='{self.bf_head}']", NS))
            nid = len(fills) + 1
            b.set("id", str(nid))
            b.find(".//hc:winBrush", NS).set("faceColor", color)
            fills.append(b)
            self.bf_extra[key] = nid
        fills.set("itemCnt", str(len(fills)))

    def _table(self, spec: dict):
        """rows, merge[(r,c,rs,cs)], head_cs/body_cs, label_col(첫 열 음영), box(1칸 상자 바탕색 키), ratio"""
        rows = spec["rows"]
        nrow, ncol = len(rows), len(rows[0])
        page = self.emp["page"]
        width = int((210 - page["left"] - page["right"]) * MM) - 600
        ratio = spec.get("ratio") or [1] * ncol
        widths = [int(width * r / sum(ratio)) for r in ratio]
        ch = spec.get("height", 1800)
        merges = {(r, c): (rs, cs) for r, c, rs, cs in spec.get("merge", [])}
        covered = {(r + i, c + j) for (r, c), (rs, cs) in merges.items()
                   for i in range(rs) for j in range(cs) if (i, j) != (0, 0)}
        p = etree.Element(f"{{{HP}}}p", id="0", paraPrIDRef=str(self.ps_ids["cell"]), styleIDRef="0",
                          pageBreak="0", columnBreak="0", merged="0")
        r = etree.SubElement(p, f"{{{HP}}}run", charPrIDRef=str(self.cs_ids["td"]))
        tbl = etree.SubElement(r, f"{{{HP}}}tbl", id=str(100 + len(self.section)), zOrder="0",
                               numberingType="TABLE", textWrap="TOP_AND_BOTTOM", textFlow="BOTH_SIDES",
                               lock="0", dropcapstyle="None", pageBreak="CELL", repeatHeader="1",
                               rowCnt=str(nrow), colCnt=str(ncol), cellSpacing="0",
                               borderFillIDRef=str(self.bf_body), noAdjust="0")
        etree.SubElement(tbl, f"{{{HP}}}sz", width=str(sum(widths)), widthRelTo="ABSOLUTE",
                         height=str(ch * nrow), heightRelTo="ABSOLUTE", protect="0")
        etree.SubElement(tbl, f"{{{HP}}}pos", treatAsChar="1", affectLSpacing="0", flowWithText="1",
                         allowOverlap="0", holdAnchorAndSO="0", vertRelTo="PARA", horzRelTo="COLUMN",
                         vertAlign="TOP", horzAlign="LEFT", vertOffset="0", horzOffset="0")
        etree.SubElement(tbl, f"{{{HP}}}outMargin", left="283", right="283", top="283", bottom="283")
        etree.SubElement(tbl, f"{{{HP}}}inMargin", left="510", right="510", top="141", bottom="141")
        box = spec.get("box")
        for ri, row in enumerate(rows):
            tr = etree.SubElement(tbl, f"{{{HP}}}tr")
            for ci, txt in enumerate(row):
                if (ri, ci) in covered:
                    continue
                rs, cs = merges.get((ri, ci), (1, 1))
                head = ri == 0 and not spec.get("no_head")
                label = spec.get("label_col") and ci == 0 and not head
                if box:
                    bf = self.bf_extra[box]
                elif head:
                    bf = self.bf_head
                elif label:
                    bf = self.bf_extra.get("label", self.bf_head)
                else:
                    bf = self.bf_body
                tc = etree.SubElement(tr, f"{{{HP}}}tc", name="", header="1" if head else "0", hasMargin="0",
                                      protect="0", editable="0", dirty="0", borderFillIDRef=str(bf))
                sl = etree.SubElement(tc, f"{{{HP}}}subList", id="", textDirection="HORIZONTAL",
                                      lineWrap="BREAK", vertAlign="CENTER", linkListIDRef="0",
                                      linkListNextIDRef="0", textWidth="0", textHeight="0",
                                      hasTextRef="0", hasNumRef="0")
                cs_name = spec.get("box_cs") if box else ("th" if head or label else "td")
                sl.append(self._p(spec.get("cell_ps", "cell"), cs_name, txt))
                etree.SubElement(tc, f"{{{HP}}}cellAddr", colAddr=str(ci), rowAddr=str(ri))
                etree.SubElement(tc, f"{{{HP}}}cellSpan", colSpan=str(cs), rowSpan=str(rs))
                etree.SubElement(tc, f"{{{HP}}}cellSz", width=str(sum(widths[ci:ci + cs])), height=str(ch * rs))
                etree.SubElement(tc, f"{{{HP}}}cellMargin", left="510", right="510", top="141", bottom="141")
        etree.SubElement(r, f"{{{HP}}}t")
        return p

    def _p(self, ps: str, cs: str, text: str):
        """'**핵심어**' 는 같은 글꼴의 굵은 글자모양(<cs>_b) run 으로 나눈다."""
        if "**" not in text or f"{cs}_b" not in self.cs_ids:
            return super()._p(ps, cs, text.replace("**", ""))
        p = super()._p(ps, cs, "")
        p.remove(p.find("hp:run", NS))
        for part in re.split(r"(\*\*[^*]+\*\*)", text):
            if not part:
                continue
            bold = part.startswith("**")
            r = etree.SubElement(p, f"{{{HP}}}run", charPrIDRef=str(self.cs_ids[f"{cs}_b" if bold else cs]))
            etree.SubElement(r, f"{{{HP}}}t").text = part.strip("*") if bold else part
        return p

    def _header_ctrl(self, text: str):
        ctrl = etree.Element(f"{{{HP}}}ctrl")
        h = etree.SubElement(ctrl, f"{{{HP}}}header", id="1", applyPageType="BOTH")
        sl = etree.SubElement(h, f"{{{HP}}}subList", id="", textDirection="HORIZONTAL", lineWrap="BREAK",
                              vertAlign="TOP", linkListIDRef="0", linkListNextIDRef="0", textWidth="0",
                              textHeight="0", hasTextRef="0", hasNumRef="0")
        sl.append(self._p("hdr", "hdr", text))
        return ctrl

    def _section(self, items: list, first_banner=None, header_text=None, page_num=False):
        sec = copy.deepcopy(self.section)
        first = sec.find("hp:p", NS)
        m = first.find(".//hp:pagePr/hp:margin", NS)
        for k, v in self.emp["page"].items():
            m.set(k, str(round(v * MM)))
        run0 = first.find("hp:run", NS)
        if header_text:
            run0.append(self._header_ctrl(header_text))
        if page_num:
            ctrl = etree.SubElement(run0, f"{{{HP}}}ctrl")
            etree.SubElement(ctrl, f"{{{HP}}}pageNum", pos="BOTTOM_CENTER", formatType="DIGIT", sideChar="-")
        if first_banner is not None:          # 결재란 표를 구역 정의와 같은 첫 문단에 둔다
            tp = self._table(first_banner)
            for rr in tp.findall("hp:run", NS):
                first.append(rr)
            for emp_run in [x for x in first.findall("hp:run", NS) if x.find("hp:t", NS) is not None
                            and not (x.find("hp:t", NS).text or "") and x.find("hp:tbl", NS) is None]:
                first.remove(emp_run)
            first.set("paraPrIDRef", str(self.ps_ids["right"]))
        for item in items:
            if item[0] == "TABLE":
                sec.append(self._table(item[1]))
            else:
                p = self._p(*item[:3])
                if len(item) > 3 and item[3] == "newpage":       # 이 문단부터 새 쪽
                    p.set("pageBreak", "1")
                sec.append(p)
        for la in list(sec.iter(f"{{{HP}}}linesegarray")):
            la.getparent().remove(la)
        return sec

    def build2(self, title: str, body: list, *, banner=None, header_text=None, page_num=False, cover=None) -> bytes:
        files = dict(self.files)
        sections = []
        if cover:
            sections.append(self._section(cover))
        sections.append(self._section(body, first_banner=banner, header_text=header_text, page_num=page_num))
        for i, sec in enumerate(sections):
            files[f"Contents/section{i}.xml"] = DECL + etree.tostring(sec, encoding="utf-8")
        header = DECL + etree.tostring(self.header, encoding="utf-8")
        files["Contents/header.xml"] = re.sub(rb'secCnt="\d+"', f'secCnt="{len(sections)}"'.encode(), header, count=1)
        hpf = files["Contents/content.hpf"].decode()
        hpf = hpf.replace("<opf:title/>", f"<opf:title>{title}</opf:title>")
        hpf = hpf.replace("synthetic-fixture-author", self.emp["author"])
        if len(sections) > 1:
            hpf = hpf.replace('<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>',
                              '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>'
                              '<opf:item id="section1" href="Contents/section1.xml" media-type="application/xml"/>')
            hpf = hpf.replace('<opf:itemref idref="section0" linear="yes"/>',
                              '<opf:itemref idref="section0" linear="yes"/><opf:itemref idref="section1" linear="yes"/>')
        files["Contents/content.hpf"] = hpf.encode()
        text = [it[2] for it in (cover or []) + body if it[0] != "TABLE"]
        files["Preview/PrvText.txt"] = "\r\n".join(text).encode("utf-8")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr(zipfile.ZipInfo("mimetype"), files.pop("mimetype"), compress_type=zipfile.ZIP_STORED)
            for name, data in files.items():
                z.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
        return buf.getvalue()


APPROVAL = {"rows": [["담당", "팀장", "실장", "원장"], ["", "", "", ""]], "ratio": [1, 1, 1, 1], "height": 1500}

CHOI = {
    "author": "최정리",
    "page": {"top": 15, "bottom": 15, "left": 20, "right": 20},
    "fonts": ["HY헤드라인M", "휴먼명조", "맑은 고딕"],
    "cs": {"title": ("HY헤드라인M", 18, True, "#FFFFFF"), "meta": ("휴먼명조", 12, False, "#000000"),
           "l1": ("HY헤드라인M", 15, False, "#000000"), "l2": ("휴먼명조", 15, False, "#000000"),
           "l2_b": ("휴먼명조", 15, True, "#000000"),
           "l3": ("휴먼명조", 13, False, "#000000"), "note": ("맑은 고딕", 11, False, "#000000"),
           "unit": ("맑은 고딕", 10, False, "#000000"), "th": ("맑은 고딕", 11, True, "#000000"),
           "td": ("맑은 고딕", 11, False, "#000000"), "hdr": ("맑은 고딕", 9, False, "#808080")},
    "ps": {"title": ("CENTER", 0, 0, 130, 0, 0), "meta": ("RIGHT", 0, 0, 160, 600, 800),
           "l1": ("JUSTIFY", 0, 0, 160, 1400, 300), "l2": ("JUSTIFY", 1300, -1300, 160, 300, 0),
           "l3": ("JUSTIFY", 2600, -1100, 160, 0, 0), "note": ("JUSTIFY", 2600, -1100, 140, 0, 0),
           "unit": ("RIGHT", 0, 0, 130, 300, 0), "cell": ("CENTER", 0, 0, 130, 0, 0),
           "right": ("RIGHT", 0, 0, 130, 0, 0), "hdr": ("RIGHT", 0, 0, 100, 0, 0)},
    "table": {"head": "#D9D9D9", "border": "SOLID"},
    "fills": {"title": "#1F4E79"},
    "docs": [
        ("2027년 스마트농업 기술보급 추진계획", [
            ("TABLE", {"rows": [["2027년 스마트농업 기술보급 추진계획"]], "box": "title", "box_cs": "title",
                       "cell_ps": "title", "no_head": True, "height": 3200}),
            ("meta", "meta", "2026. 12. 1.  보급지원팀"),
            ("l1", "l1", "□ 추진 배경"),
            ("l2", "l2", " ㅇ **스마트농업 실증 결과** 생산성이 평균 18% 향상되었으나 보급률은 9%에 그침"),
            ("l3", "l3", "  - 농가 부담 장비 비용과 운영 교육 부족이 주요 원인으로 조사됨"),
            ("l2", "l2", " ㅇ 지역별 편차가 커 맞춤형 보급 전략이 필요함"),
            ("l1", "l1", "□ 추진 목표"),
            ("unit", "unit", "(단위: 농가, 억 원)"),
            ("TABLE", {"rows": [["구분", "분야", "2026", "2027"], ["시설원예", "온실 환경제어", "120", "180"],
                                ["시설원예", "양액 관리", "80", "110"], ["축산", "사양 관리", "60", "90"],
                                ["합계", "", "260", "380"]],
                       "merge": [(1, 0, 2, 1), (4, 0, 1, 2)], "ratio": [2, 3, 2, 2]}),
            ("l1", "l1", "□ 세부 추진 과제"),
            ("l2", "l2", " ㅇ **(장비 지원)** 소규모 농가 대상 환경제어 장비 구입비 50% 지원"),
            ("l3", "l3", "  - 농가당 최대 1,500만 원, 자부담 50%"),
            ("l2", "l2", " ㅇ **(교육)** 권역별 현장 실습교육을 연 6회 운영"),
            ("note", "note", "  ※ 교육 수료 농가에 장비 지원 우선 선정 가점 부여"),
            ("l1", "l1", "□ 향후 계획"),
            ("l2", "l2", " ㅇ 1월 중 시행공고, 3월 대상 농가 선정 예정"),
        ]),
        ("농업인 디지털 역량 교육 결과 보고", [
            ("TABLE", {"rows": [["농업인 디지털 역량 교육 결과 보고"]], "box": "title", "box_cs": "title",
                       "cell_ps": "title", "no_head": True, "height": 3200}),
            ("meta", "meta", "2026. 11. 20.  보급지원팀"),
            ("l1", "l1", "□ 교육 개요"),
            ("l2", "l2", " ㅇ **(기간)** 2026. 9. ~ 11., 권역별 4회"),
            ("l2", "l2", " ㅇ **(대상)** 청년농업인 및 귀농인 212명"),
            ("l1", "l1", "□ 교육 결과"),
            ("unit", "unit", "(단위: 명, 점)"),
            ("TABLE", {"rows": [["권역", "과정", "수료", "만족도"], ["중부", "스마트팜 기초", "58", "4.6"],
                                ["중부", "데이터 활용", "41", "4.4"], ["남부", "스마트팜 기초", "63", "4.7"],
                                ["합계", "", "162", "4.6"]],
                       "merge": [(1, 0, 2, 1), (4, 0, 1, 2)], "ratio": [2, 3, 2, 2]}),
            ("l2", "l2", " ㅇ **수료율 76%**로 전년 대비 8%p 향상"),
            ("l3", "l3", "  - 실습 비중을 늘린 과정의 만족도가 높았음"),
            ("note", "note", "  ※ 만족도는 5점 척도"),
            ("l1", "l1", "□ 개선 방향"),
            ("l2", "l2", " ㅇ 고급 과정 신설 및 온라인 복습 콘텐츠 제공 필요"),
        ]),
    ],
}

JUNG = {
    "author": "정공문",
    "page": {"top": 20, "bottom": 15, "left": 20, "right": 20},
    "fonts": ["맑은 고딕", "휴먼명조"],
    "cs": {"org": ("휴먼명조", 22, True, "#000000"), "label": ("맑은 고딕", 12, True, "#000000"),
           "body": ("맑은 고딕", 12, False, "#000000"), "sign": ("휴먼명조", 20, True, "#000000"),
           "th": ("맑은 고딕", 11, True, "#000000"), "td": ("맑은 고딕", 11, False, "#000000"),
           "hdr": ("맑은 고딕", 9, False, "#808080")},
    "ps": {"org": ("CENTER", 0, 0, 160, 0, 1400), "label": ("LEFT", 0, 0, 160, 0, 0),
           "n1": ("JUSTIFY", 0, 0, 160, 600, 0), "n2": ("JUSTIFY", 1200, -1200, 160, 0, 0),
           "n3": ("JUSTIFY", 2400, -1200, 160, 0, 0), "n4": ("JUSTIFY", 3600, -1200, 160, 0, 0),
           "attach": ("LEFT", 0, 0, 160, 1200, 0), "sign": ("CENTER", 0, 0, 160, 2400, 0),
           "cell": ("CENTER", 0, 0, 130, 0, 0), "right": ("RIGHT", 0, 0, 130, 0, 0), "hdr": ("RIGHT", 0, 0, 100, 0, 0)},
    "table": {"head": "#F2F2F2", "border": "SOLID"},
    "docs": [
        ("2027년 기술이전 설명회 참가 안내", [
            ("org", "org", "가 상 농 업 진 흥 원"),
            ("label", "label", "수신  수신자 참조"),
            ("label", "label", "제목  2027년 기술이전 설명회 참가 안내"),
            ("n1", "body", "1. 귀 기관의 무궁한 발전을 기원합니다."),
            ("n1", "body", "2. 우리 원에서는 유망기술의 산업계 확산을 위하여 기술이전 설명회를 아래와 같이 개최하오니 많은 참가 바랍니다."),
            ("n2", "body", "가. 일시: 2027. 3. 15.(월) 14:00~17:00"),
            ("n2", "body", "나. 장소: 가상농업진흥원 대강당"),
            ("n2", "body", "다. 내용"),
            ("n3", "body", "1) 유망기술 발표 (10개 기술)"),
            ("n3", "body", "2) 1:1 기술상담"),
            ("n4", "body", "가) 사전 신청 기업 우선 배정"),
            ("n2", "body", "라. 참가 신청: 2027. 3. 8.(월)까지 붙임 신청서 제출"),
            ("attach", "body", "붙임  참가 신청서 1부.  끝."),
            ("sign", "sign", "가상농업진흥원장"),
        ]),
        ("농업기술 실용화 사업 협조 요청", [
            ("org", "org", "가 상 농 업 진 흥 원"),
            ("label", "label", "수신  각 도 농업기술원장"),
            ("label", "label", "제목  농업기술 실용화 사업 수요조사 협조 요청"),
            ("n1", "body", "1. 관련: 가상농업진흥원-1234(2026. 11. 2.)"),
            ("n1", "body", "2. 2027년 농업기술 실용화 사업 추진을 위하여 다음과 같이 수요조사를 실시하오니 협조 바랍니다."),
            ("n2", "body", "가. 조사 대상: 도내 농업경영체 및 농식품 기업"),
            ("n2", "body", "나. 조사 기간: 2026. 12. 1. ~ 12. 20."),
            ("n2", "body", "다. 제출 방법"),
            ("n3", "body", "1) 붙임 서식 작성 후 전자우편 제출"),
            ("n3", "body", "2) 문의: 사업화지원팀"),
            ("TABLE", {"rows": [["구분", "제출 기한", "제출처"], ["수요조사서", "12. 20.", "사업화지원팀"],
                                ["추천 명단", "12. 20.", "사업화지원팀"]], "ratio": [2, 2, 3]}),
            ("attach", "body", "붙임  수요조사서 1부.  끝."),
            ("sign", "sign", "가상농업진흥원장"),
        ]),
    ],
}

HAN = {
    "author": "한회의",
    "page": {"top": 20, "bottom": 20, "left": 22, "right": 22},
    "fonts": ["나눔고딕", "나눔명조"],
    "cs": {"cover": ("나눔고딕", 26, True, "#000000"), "cdate": ("나눔고딕", 16, False, "#000000"),
           "corg": ("나눔고딕", 18, True, "#000000"), "title": ("나눔고딕", 17, True, "#000000"),
           "h1": ("나눔고딕", 13, True, "#2E5E8C"), "h2": ("나눔고딕", 11, True, "#000000"),
           "body": ("나눔명조", 11, False, "#000000"), "th": ("나눔고딕", 10, True, "#000000"),
           "td": ("나눔고딕", 10, False, "#000000"), "hdr": ("나눔고딕", 9, False, "#808080")},
    "ps": {"cover": ("CENTER", 0, 0, 160, 8000, 3000), "cdate": ("CENTER", 0, 0, 160, 0, 6000),
           "corg": ("CENTER", 0, 0, 160, 0, 0), "title": ("CENTER", 0, 0, 160, 0, 1000),
           "h1": ("LEFT", 0, 0, 160, 1200, 400), "h2": ("LEFT", 1000, 0, 160, 600, 200),
           "body": ("JUSTIFY", 2000, 0, 170, 0, 200), "cell": ("LEFT", 0, 0, 130, 0, 0),
           "right": ("RIGHT", 0, 0, 130, 0, 0), "hdr": ("RIGHT", 0, 0, 100, 0, 0)},
    "heading": {"h1": ("NUMBER", 0), "h2": ("NUMBER", 1)},
    "table": {"head": "#DEEAF6", "border": "SOLID"},
    "fills": {"label": "#F2F2F2"},
    "docs": [
        ("기술사업화 협의회 회의 결과", [
            ("title", "title", "제3차 기술사업화 협의회 회의 결과"),
            ("TABLE", {"rows": [["일시", "2026. 11. 18.(수) 14:00~16:00"], ["장소", "가상농업진흥원 3층 회의실"],
                                ["참석", "협의회 위원 9명, 사업화지원팀 3명"]],
                       "no_head": True, "label_col": True, "ratio": [1, 4]}),
            ("h1", "h1", "회의 안건"),
            ("body", "body", "2027년 기술사업화 지원사업 운영 방향과 성과지표 개선안을 논의하였습니다."),
            ("h1", "h1", "주요 논의 내용", "newpage"),
            ("h2", "h2", "지원사업 운영 방향"),
            ("body", "body", "지원 대상을 초기 창업기업까지 넓히고, 단계별 지원 체계를 도입하기로 하였습니다."),
            ("h2", "h2", "성과지표 개선"),
            ("body", "body", "계약 건수 중심 지표에 매출 연계 지표를 추가하는 방안을 검토하기로 하였습니다."),
            ("h1", "h1", "향후 조치 사항", "newpage"),
            ("body", "body", "사업화지원팀은 12월 중 운영지침 개정안을 마련하여 차기 회의에 보고합니다."),
        ]),
        ("현장 의견 수렴 간담회 결과", [
            ("title", "title", "농업기술 실용화 현장 간담회 결과"),
            ("TABLE", {"rows": [["일시", "2026. 10. 7.(수) 10:00~12:00"], ["장소", "중부권 농업기술센터"],
                                ["참석", "농업인 12명, 기업 4개사"]],
                       "no_head": True, "label_col": True, "ratio": [1, 4]}),
            ("h1", "h1", "간담회 개요"),
            ("body", "body", "실용화 사업에 대한 현장의 의견을 듣고 개선 과제를 찾기 위해 마련하였습니다."),
            ("h1", "h1", "주요 건의 사항", "newpage"),
            ("h2", "h2", "장비 지원"),
            ("body", "body", "소규모 농가의 장비 구입 부담을 줄여 달라는 의견이 많았습니다."),
            ("h2", "h2", "교육"),
            ("body", "body", "현장 실습 위주의 교육을 늘려 달라는 요청이 있었습니다."),
            ("h1", "h1", "조치 계획", "newpage"),
            ("body", "body", "건의 사항은 내년도 사업 계획에 반영 여부를 검토하여 회신할 예정입니다."),
        ]),
    ],
}
HAN_COVER = [("cover", "cover", "회 의 결 과 보 고"), ("cdate", "cdate", "2026. 11."), ("corg", "corg", "가상농업진흥원 사업화지원팀")]


def _png(w: int = 160, h: int = 90) -> bytes:
    import struct
    import zlib
    rows = b"".join(b"\x00" + b"".join(bytes((31 + x % 60, 78 + y % 90, 121)) for x in range(w)) for y in range(h))
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def add_figure(data: bytes, before_text: str, caption: str) -> bytes:
    """python-hwpx 로 그림을 넣고, 그림 문단과 설명 줄을 before_text 문단 앞으로 옮긴다."""
    import tempfile
    from hwpx import HwpxDocument
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "in.hwpx"
        src.write_bytes(data)
        doc = HwpxDocument.open(str(src))
        doc.add_picture(_png(), "png", width_mm=120, height_mm=68, alignment="CENTER")
        doc.add_paragraph(caption)
        out = Path(td) / "out.hwpx"
        doc.save(str(out))
        data = out.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = {n: z.read(n) for n in z.namelist()}
    sec = etree.fromstring(files["Contents/section0.xml"])
    paras = sec.findall("hp:p", NS)
    pic_p, cap_p = paras[-2], paras[-1]
    target = next(p for p in paras if "".join(t.text or "" for t in p.iter(f"{{{HP}}}t")).strip().startswith(before_text))
    target.addprevious(pic_p)
    target.addprevious(cap_p)
    for la in list(sec.iter(f"{{{HP}}}linesegarray")):
        la.getparent().remove(la)
    files["Contents/section0.xml"] = DECL + etree.tostring(sec, encoding="utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), files.pop("mimetype"), compress_type=zipfile.ZIP_STORED)
        for name, d in files.items():
            z.writestr(name, d, compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def add_footnote(data: bytes, para_contains: str, note: str, after: str) -> bytes:
    """python-hwpx 로 문단의 after 글 바로 뒤에 각주를 단다."""
    import tempfile
    from hwpx import HwpxDocument
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "in.hwpx"
        src.write_bytes(data)
        doc = HwpxDocument.open(str(src))
        p = next(x for x in doc.paragraphs if para_contains in x.text)
        p.add_footnote(note, offset=p.text.index(after) + len(after))
        out = Path(td) / "out.hwpx"
        doc.save(str(out))
        data = out.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = {n: z.read(n) for n in z.namelist()}
    sec = etree.fromstring(files["Contents/section0.xml"])
    for la in list(sec.iter(f"{{{HP}}}linesegarray")):
        la.getparent().remove(la)
    files["Contents/section0.xml"] = DECL + etree.tostring(sec, encoding="utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), files.pop("mimetype"), compress_type=zipfile.ZIP_STORED)
        for name, d in files.items():
            z.writestr(name, d, compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def build_all(out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ms.skeleton_path()) as z:
        skel = {n: z.read(n) for n in z.namelist()}
    paths = []
    for emp, opts in [(CHOI, dict(banner=APPROVAL, header_text="가상농업진흥원 보급지원팀", page_num=True)),
                      (JUNG, dict(page_num=True)),
                      (HAN, dict(cover=HAN_COVER, header_text="회의 결과", page_num=True))]:
        for title, body in emp["docs"]:
            b = StressBuilder(skel, emp)
            data = b.build2(title, body, **opts)
            if title == "농업인 디지털 역량 교육 결과 보고":
                data = add_footnote(data, "수료율 76%", "수료율은 전 과정 출석률 80% 이상인 교육생 비율",
                                    after="수료율 76%")
            if title == "2027년 스마트농업 기술보급 추진계획":
                data = add_figure(data, "□ 세부 추진 과제", "<그림 1> 스마트농업 기술보급 추진체계")
            name = f"{emp['author']}_{re.sub(r'[^0-9A-Za-z가-힣]+', '_', title).strip('_')}.hwpx"
            (out / name).write_bytes(data)
            paths.append(out / name)
    return paths


if __name__ == "__main__":
    for p in build_all(Path(sys.argv[1] if len(sys.argv) > 1 else "stress")):
        print(p.name, p.stat().st_size)
