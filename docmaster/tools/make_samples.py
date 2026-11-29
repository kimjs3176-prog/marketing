#!/usr/bin/env python3
"""문서의달인 체험용 샘플 HWPX 생성기.

가상의 직원 3명이 각자 다른 서식 습관으로 작성한 문서를 만든다.
한컴 기본 빈 문서(Skeleton.hwpx, python-hwpx 패키지에 포함)를 바탕으로
header.xml 에 글꼴·글자모양·문단모양·테두리를 추가하고 section0.xml 본문을 채운다.

    pip install python-hwpx lxml
    python3 docmaster/tools/make_samples.py docmaster/samples
"""
from __future__ import annotations

import copy
import io
import json
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
HH = "http://www.hancom.co.kr/hwpml/2011/head"
HC = "http://www.hancom.co.kr/hwpml/2011/core"
NS = {"hp": HP, "hh": HH, "hc": HC}
MM = 7200 / 25.4  # HWPUNIT per mm


def skeleton_path() -> Path:
    import hwpx  # noqa: PLC0415

    return Path(hwpx.__file__).parent / "data" / "Skeleton.hwpx"


# ---------------------------------------------------------------- 문서 정의
# 각 직원: 글꼴, 글자모양(cs), 문단모양(ps), 여백, 문서들
# 문서 본문 항목: (문단모양, 글자모양, 텍스트) 또는 ("TABLE", 표정의)

KIM = {
    "author": "김보고",
    "page": {"top": 20, "bottom": 15, "left": 20, "right": 20},
    "fonts": ["HY헤드라인M", "휴먼명조", "맑은 고딕"],
    "cs": {
        "title": ("HY헤드라인M", 20, True, "#000000"),
        "meta": ("휴먼명조", 12, False, "#000000"),
        "l1": ("HY헤드라인M", 15, False, "#000000"),
        "l2": ("휴먼명조", 15, False, "#000000"),
        "l3": ("휴먼명조", 14, False, "#000000"),
        "note": ("맑은 고딕", 12, False, "#333333"),
        "th": ("맑은 고딕", 12, True, "#000000"),
        "td": ("맑은 고딕", 12, False, "#000000"),
    },
    "ps": {
        "title": ("CENTER", 0, 0, 160, 0, 1200),
        "meta": ("RIGHT", 0, 0, 160, 0, 1200),
        "l1": ("JUSTIFY", 0, 0, 160, 1500, 300),
        "l2": ("JUSTIFY", 1500, -1500, 160, 300, 0),
        "l3": ("JUSTIFY", 3000, -1400, 160, 0, 0),
        "note": ("JUSTIFY", 3000, -1200, 140, 0, 0),
        "cell": ("CENTER", 0, 0, 130, 0, 0),
    },
    "table": {"head": "#DCE6F2", "border": "SOLID"},
    "docs": [
        ("2026년 기술이전 활성화 추진계획", [
            ("title", "title", "2026년 기술이전 활성화 추진계획"),
            ("meta", "meta", "2026. 1. 12.  기술사업화실"),
            ("l1", "l1", "□ 추진 배경"),
            ("l2", "l2", "○ 국유특허 보유 건수는 증가하였으나 이전율은 3년째 정체 상태임"),
            ("l3", "l3", "- 2025년 이전율 18.2%로 전년 대비 0.4%p 증가에 그침"),
            ("l2", "l2", "○ 수요기업 발굴 경로가 설명회 중심으로 한정되어 있음"),
            ("l1", "l1", "□ 추진 목표"),
            ("l2", "l2", "○ 기술이전 계약 420건, 기술료 수입 35억 원 달성"),
            ("TABLE", {"rows": [["구분", "2025 실적", "2026 목표", "증감"],
                                ["이전 건수", "388건", "420건", "+32건"],
                                ["기술료", "31.2억 원", "35억 원", "+3.8억 원"]]}),
            ("l1", "l1", "□ 주요 추진 과제"),
            ("l2", "l2", "○ (수요 발굴) 업종별 테마 파트너링을 연 4회로 확대함"),
            ("l3", "l3", "- 과학원별 유망기술 10선을 선정하여 사전 매칭 실시"),
            ("l3", "l3", "- 상담 결과를 기술이전 DB에 등록하여 후속 관리"),
            ("l2", "l2", "○ (홍보 강화) 기술소개 영상과 특허 시리즈 페이지를 격주 발행함"),
            ("note", "note", "※ 홍보 채널별 성과는 분기마다 점검하여 예산을 조정"),
            ("l1", "l1", "□ 향후 계획"),
            ("l2", "l2", "○ 1분기 내 과제별 세부 실행계획 수립 및 담당자 지정 예정"),
        ]),
        ("농식품 테마기술 파트너링 결과 보고", [
            ("title", "title", "농식품 테마기술 파트너링 결과 보고"),
            ("meta", "meta", "2026. 9. 15.  기술사업화실"),
            ("l1", "l1", "□ 행사 개요"),
            ("l2", "l2", "○ (일시·장소) 2026. 9. 9.(수) 14:00, 서울성암아트홀"),
            ("l2", "l2", "○ (참석) 수요기업 62개사, 발명자 및 관계자 등 140여 명"),
            ("l1", "l1", "□ 주요 결과"),
            ("l2", "l2", "○ 1:1 기술상담 48건 진행, 이 중 이전 의향 기업 17개사 확보함"),
            ("l3", "l3", "- 가공·안전 분야 상담이 21건으로 가장 많았음"),
            ("TABLE", {"rows": [["분야", "상담", "이전 의향"],
                                ["가공·안전", "21건", "8개사"],
                                ["디지털 품질", "15건", "5개사"],
                                ["정밀제어·저장", "12건", "4개사"]]}),
            ("l1", "l1", "□ 개선 사항"),
            ("l2", "l2", "○ 상담 시간이 부족하다는 의견이 많아 차기 행사 시 확대 필요"),
            ("note", "note", "※ 참가기업 만족도 4.6점(5점 만점)"),
            ("l1", "l1", "□ 후속 조치"),
            ("l2", "l2", "○ 이전 의향 기업 대상 10월 중 개별 방문 상담 실시 예정"),
        ]),
        ("직무발명 보상금 지급 기준 개선안", [
            ("title", "title", "직무발명 보상금 지급 기준 개선안"),
            ("meta", "meta", "2026. 5. 20.  지식재산팀"),
            ("l1", "l1", "□ 현황 및 문제점"),
            ("l2", "l2", "○ 처분보상금 산정 기준이 기관별로 달라 형평성 문제가 제기됨"),
            ("l3", "l3", "- 동일 기술료 기준 보상금 편차 최대 1.8배"),
            ("l1", "l1", "□ 개선 방향"),
            ("l2", "l2", "○ 처분보상금 산정 방식을 기술료 구간별 정률제로 일원화함"),
            ("l2", "l2", "○ 지급 시기를 기술료 입금 후 3개월 이내로 명시함"),
            ("note", "note", "※ 관련 규정 개정은 이사회 의결 후 시행"),
            ("l1", "l1", "□ 기대 효과"),
            ("l2", "l2", "○ 발명자 신뢰도 제고 및 우수 발명 신고 증가 기대"),
        ]),
    ],
}

LEE = {
    "author": "이기획",
    "page": {"top": 25, "bottom": 20, "left": 25, "right": 25},
    "fonts": ["맑은 고딕", "나눔고딕"],
    "cs": {
        "title": ("맑은 고딕", 18, True, "#1F3864"),
        "meta": ("맑은 고딕", 10, False, "#595959"),
        "l1": ("맑은 고딕", 14, True, "#1F3864"),
        "l2": ("맑은 고딕", 12, True, "#000000"),
        "l3": ("맑은 고딕", 11, False, "#000000"),
        "body": ("맑은 고딕", 11, False, "#000000"),
        "th": ("맑은 고딕", 10, True, "#FFFFFF"),
        "td": ("맑은 고딕", 10, False, "#000000"),
    },
    "ps": {
        "title": ("LEFT", 0, 0, 150, 0, 400),
        "meta": ("LEFT", 0, 0, 150, 0, 1600),
        "l1": ("LEFT", 0, 0, 150, 1800, 600),
        "l2": ("LEFT", 1000, 0, 150, 800, 300),
        "l3": ("JUSTIFY", 2400, -1100, 150, 0, 200),
        "body": ("JUSTIFY", 2400, 0, 150, 0, 200),
        "cell": ("CENTER", 0, 0, 120, 0, 0),
    },
    "table": {"head": "#2F5496", "border": "SOLID"},
    "docs": [
        ("스마트팜 실증사업 기획안", [
            ("title", "title", "스마트팜 실증사업 기획안"),
            ("meta", "meta", "작성: 기획조정실 · 2026. 3. 4."),
            ("l1", "l1", "Ⅰ. 사업 개요"),
            ("l2", "l2", "1. 추진 목적"),
            ("l3", "l3", "가. 개발 기술의 현장 적용성을 검증하고 사업화 기반을 마련합니다."),
            ("l3", "l3", "나. 실증 데이터를 활용해 수요기업의 도입 부담을 낮춥니다."),
            ("l2", "l2", "2. 사업 기간 및 예산"),
            ("TABLE", {"rows": [["항목", "내용"],
                                ["기간", "2026. 4. ~ 2027. 3. (12개월)"],
                                ["예산", "총 4억 2천만 원"],
                                ["대상", "시설원예 농가 12곳"]]}),
            ("l1", "l1", "Ⅱ. 추진 내용"),
            ("l2", "l2", "1. 실증 단계"),
            ("l3", "l3", "가. 1단계(4~6월): 대상 농가 선정 및 장비 설치를 진행합니다."),
            ("l3", "l3", "나. 2단계(7~12월): 생육 데이터를 수집하고 성과를 분석합니다."),
            ("body", "body", "실증 결과는 분기별 보고서로 정리하여 공유할 계획입니다."),
            ("l1", "l1", "Ⅲ. 기대 효과"),
            ("l3", "l3", "가. 실증 농가 생산성 15% 향상을 목표로 합니다."),
        ]),
        ("기술이전 설명회 운영 계획", [
            ("title", "title", "기술이전 설명회 운영 계획"),
            ("meta", "meta", "작성: 기술사업화실 · 2026. 6. 18."),
            ("l1", "l1", "Ⅰ. 개요"),
            ("l2", "l2", "1. 목적"),
            ("l3", "l3", "가. 유망 특허기술을 수요기업에 소개하고 이전 상담을 연계합니다."),
            ("l2", "l2", "2. 일정 및 장소"),
            ("TABLE", {"rows": [["구분", "일시", "장소"],
                                ["1회차", "2026. 9. 14.", "ST 과학기술컨벤션센터"],
                                ["2회차", "2026. 10. 13.", "서울성암아트홀"]]}),
            ("l1", "l1", "Ⅱ. 세부 운영 방안"),
            ("l2", "l2", "1. 프로그램 구성"),
            ("l3", "l3", "가. 기술 발표, 1:1 상담, 네트워킹 순으로 운영합니다."),
            ("l3", "l3", "나. 발표 기술은 과학원별 추천을 받아 선정합니다."),
            ("l2", "l2", "2. 홍보"),
            ("l3", "l3", "가. 행사 홍보 페이지와 뉴스레터로 사전 등록을 받습니다."),
            ("l1", "l1", "Ⅲ. 소요 예산"),
            ("body", "body", "회차당 1,800만 원, 총 3,600만 원을 사업비에서 집행합니다."),
        ]),
        ("사내 교육 프로그램 개편 제안", [
            ("title", "title", "사내 교육 프로그램 개편 제안"),
            ("meta", "meta", "작성: 인재개발팀 · 2026. 8. 2."),
            ("l1", "l1", "Ⅰ. 현황"),
            ("l3", "l3", "가. 집합교육 위주로 운영되어 참여율이 낮습니다."),
            ("l1", "l1", "Ⅱ. 개편 방향"),
            ("l2", "l2", "1. 교육 방식"),
            ("l3", "l3", "가. 온라인 강의와 실습 워크숍을 병행합니다."),
            ("l3", "l3", "나. 직무별 필수 과정을 지정합니다."),
            ("TABLE", {"rows": [["과정", "대상", "시간"],
                                ["문서 작성 실무", "전 직원", "8시간"],
                                ["기술가치평가 기초", "사업화 부서", "16시간"]]}),
            ("l1", "l1", "Ⅲ. 추진 일정"),
            ("body", "body", "9월 중 시범 운영 후 11월부터 전면 시행합니다."),
        ]),
    ],
}

PARK = {
    "author": "박간결",
    "page": {"top": 15, "bottom": 15, "left": 18, "right": 18},
    "fonts": ["나눔고딕", "나눔고딕 ExtraBold"],
    "cs": {
        "title": ("나눔고딕 ExtraBold", 16, True, "#000000"),
        "l1": ("나눔고딕 ExtraBold", 13, True, "#C00000"),
        "l2": ("나눔고딕", 12, False, "#000000"),
        "l3": ("나눔고딕", 11, False, "#404040"),
        "th": ("나눔고딕", 11, True, "#000000"),
        "td": ("나눔고딕", 11, False, "#000000"),
    },
    "ps": {
        "title": ("CENTER", 0, 0, 130, 0, 800),
        "l1": ("LEFT", 0, 0, 130, 1000, 200),
        "l2": ("JUSTIFY", 800, -800, 130, 0, 0),
        "l3": ("JUSTIFY", 1800, -800, 130, 0, 0),
        "cell": ("CENTER", 0, 0, 120, 0, 0),
    },
    "table": {"head": "#E7E6E6", "border": "SOLID"},
    "docs": [
        ("주간 업무 요약 (11월 2주차)", [
            ("title", "title", "주간 업무 요약 (11월 2주차)"),
            ("l1", "l1", "■ 완료"),
            ("l2", "l2", "▶ 특허 시리즈 No.02 발행 (조회 1,240회)"),
            ("l2", "l2", "▶ 파트너링 vol.04 결과 보고 완료"),
            ("l1", "l1", "■ 진행 중"),
            ("l2", "l2", "▶ 기술소개 영상 5건 제작"),
            ("l3", "l3", "· 나레이션 수정 1건 남음, 11/20 완료 목표"),
            ("l1", "l1", "■ 이슈"),
            ("TABLE", {"rows": [["이슈", "영향", "조치"],
                                ["영상 용량 초과", "페이지 로딩 지연", "압축 재인코딩"],
                                ["도면 해상도 부족", "인쇄물 품질 저하", "원본 재요청"]]}),
        ]),
        ("주간 업무 요약 (11월 3주차)", [
            ("title", "title", "주간 업무 요약 (11월 3주차)"),
            ("l1", "l1", "■ 완료"),
            ("l2", "l2", "▶ 기술소개 영상 5건 게시"),
            ("l3", "l3", "· 표지 3D 효과 제거 후 재게시"),
            ("l1", "l1", "■ 진행 중"),
            ("l2", "l2", "▶ 특허 시리즈 No.03 기획"),
            ("l1", "l1", "■ 다음 주 계획"),
            ("TABLE", {"rows": [["업무", "담당", "기한"],
                                ["No.03 특허 선정", "박간결", "11/27"],
                                ["뉴스레터 발송", "홍보팀", "11/28"]]}),
        ]),
    ],
}

EMPLOYEES = [KIM, LEE, PARK]


# ---------------------------------------------------------------- 빌더
class Builder:
    def __init__(self, skel: dict[str, bytes], emp: dict):
        self.files = dict(skel)
        self.emp = emp
        self.header = etree.fromstring(self.files["Contents/header.xml"])
        self.section = etree.fromstring(self.files["Contents/section0.xml"])
        self.font_ids: dict[str, int] = {}
        self.cs_ids: dict[str, int] = {}
        self.ps_ids: dict[str, int] = {}
        self._add_fonts()
        self._add_char_props()
        self._add_para_props()
        self._add_border_fills()

    # -- header
    def _add_fonts(self):
        for ff in self.header.iterfind(".//hh:fontface", NS):
            base = ff.find("hh:font", NS)
            n = len(ff.findall("hh:font", NS))
            for i, face in enumerate(self.emp["fonts"]):
                f = copy.deepcopy(base)
                f.set("id", str(n + i))
                f.set("face", face)
                ff.append(f)
                self.font_ids[face] = n + i
            ff.set("fontCnt", str(n + len(self.emp["fonts"])))

    def _add_char_props(self):
        props = self.header.find(".//hh:charProperties", NS)
        base = props.find("hh:charPr", NS)
        n = len(props)
        for i, (name, (face, pt, bold, color)) in enumerate(self.emp["cs"].items()):
            c = copy.deepcopy(base)
            c.set("id", str(n + i))
            c.set("height", str(int(pt * 100)))
            c.set("textColor", color)
            fid = str(self.font_ids[face])
            fr = c.find("hh:fontRef", NS)
            for k in fr.attrib:
                fr.set(k, fid)
            if bold:
                c.find("hh:relSz", NS).addnext(etree.Element(f"{{{HH}}}bold"))
            props.append(c)
            self.cs_ids[name] = n + i
        props.set("itemCnt", str(len(props)))

    def _add_para_props(self):
        props = self.header.find(".//hh:paraProperties", NS)
        base = props.find("hh:paraPr", NS)
        n = len(props)
        for i, (name, (align, left, intent, line, prev, nxt)) in enumerate(self.emp["ps"].items()):
            p = copy.deepcopy(base)
            p.set("id", str(n + i))
            p.find("hh:align", NS).set("horizontal", align)
            for mult, branch in ((1, "hp:case"), (2, "hp:default")):
                br = p.find(f".//{branch}", NS)
                m = br.find("hh:margin", NS)
                m.find("hc:intent", NS).set("value", str(intent * mult))
                m.find("hc:left", NS).set("value", str(left * mult))
                m.find("hc:prev", NS).set("value", str(prev * mult))
                m.find("hc:next", NS).set("value", str(nxt * mult))
                br.find("hh:lineSpacing", NS).set("value", str(line))
            props.append(p)
            self.ps_ids[name] = n + i
        props.set("itemCnt", str(len(props)))

    def _add_border_fills(self):
        fills = self.header.find(".//hh:borderFills", NS)
        base = fills.find("hh:borderFill", NS)
        n = len(fills)
        self.bf_body = n + 1
        self.bf_head = n + 2
        for idx, color in ((self.bf_body, None), (self.bf_head, self.emp["table"]["head"])):
            b = copy.deepcopy(base)
            b.set("id", str(idx))
            for side in ("leftBorder", "rightBorder", "topBorder", "bottomBorder"):
                e = b.find(f"hh:{side}", NS)
                e.set("type", self.emp["table"]["border"])
                e.set("width", "0.12 mm")
            b.find("hh:diagonal", NS).set("type", "NONE")
            if color:
                fb = etree.SubElement(b, f"{{{HC}}}fillBrush")
                etree.SubElement(fb, f"{{{HC}}}winBrush", faceColor=color, hatchColor="#999999", alpha="0")
            fills.append(b)
        fills.set("itemCnt", str(len(fills)))

    # -- section
    def _p(self, ps: str, cs: str, text: str):
        p = etree.Element(f"{{{HP}}}p", id="0", paraPrIDRef=str(self.ps_ids[ps]), styleIDRef="0",
                          pageBreak="0", columnBreak="0", merged="0")
        r = etree.SubElement(p, f"{{{HP}}}run", charPrIDRef=str(self.cs_ids[cs]))
        etree.SubElement(r, f"{{{HP}}}t").text = text
        return p

    def _table(self, spec: dict):
        rows = spec["rows"]
        ncol = len(rows[0])
        page = self.emp["page"]
        width = int((210 - page["left"] - page["right"]) * MM) - 600
        cw = width // ncol
        ch = 1800
        p = etree.Element(f"{{{HP}}}p", id="0", paraPrIDRef=str(self.ps_ids["cell"]), styleIDRef="0",
                          pageBreak="0", columnBreak="0", merged="0")
        r = etree.SubElement(p, f"{{{HP}}}run", charPrIDRef=str(self.cs_ids["td"]))
        tbl = etree.SubElement(r, f"{{{HP}}}tbl", id="1", zOrder="0", numberingType="TABLE",
                               textWrap="TOP_AND_BOTTOM", textFlow="BOTH_SIDES", lock="0",
                               dropcapstyle="None", pageBreak="CELL", repeatHeader="1",
                               rowCnt=str(len(rows)), colCnt=str(ncol), cellSpacing="0",
                               borderFillIDRef=str(self.bf_body), noAdjust="0")
        etree.SubElement(tbl, f"{{{HP}}}sz", width=str(cw * ncol), widthRelTo="ABSOLUTE",
                         height=str(ch * len(rows)), heightRelTo="ABSOLUTE", protect="0")
        etree.SubElement(tbl, f"{{{HP}}}pos", treatAsChar="1", affectLSpacing="0", flowWithText="1",
                         allowOverlap="0", holdAnchorAndSO="0", vertRelTo="PARA", horzRelTo="COLUMN",
                         vertAlign="TOP", horzAlign="LEFT", vertOffset="0", horzOffset="0")
        etree.SubElement(tbl, f"{{{HP}}}outMargin", left="283", right="283", top="283", bottom="283")
        etree.SubElement(tbl, f"{{{HP}}}inMargin", left="510", right="510", top="141", bottom="141")
        for ri, row in enumerate(rows):
            tr = etree.SubElement(tbl, f"{{{HP}}}tr")
            for ci, txt in enumerate(row):
                head = ri == 0
                tc = etree.SubElement(tr, f"{{{HP}}}tc", name="", header="1" if head else "0",
                                      hasMargin="0", protect="0", editable="0", dirty="0",
                                      borderFillIDRef=str(self.bf_head if head else self.bf_body))
                sl = etree.SubElement(tc, f"{{{HP}}}subList", id="", textDirection="HORIZONTAL",
                                      lineWrap="BREAK", vertAlign="CENTER", linkListIDRef="0",
                                      linkListNextIDRef="0", textWidth="0", textHeight="0",
                                      hasTextRef="0", hasNumRef="0")
                sl.append(self._p("cell", "th" if head else "td", txt))
                etree.SubElement(tc, f"{{{HP}}}cellAddr", colAddr=str(ci), rowAddr=str(ri))
                etree.SubElement(tc, f"{{{HP}}}cellSpan", colSpan="1", rowSpan="1")
                etree.SubElement(tc, f"{{{HP}}}cellSz", width=str(cw), height=str(ch))
                etree.SubElement(tc, f"{{{HP}}}cellMargin", left="510", right="510", top="141", bottom="141")
        etree.SubElement(r, f"{{{HP}}}t")
        return p

    def build(self, title: str, body: list) -> bytes:
        sec = copy.deepcopy(self.section)
        first = sec.find("hp:p", NS)
        m = first.find(".//hp:pagePr/hp:margin", NS)
        for k, v in self.emp["page"].items():
            m.set(k, str(round(v * MM)))
        # 첫 문단(구역 정의)은 빈 텍스트 그대로 두고 그 뒤에 본문을 붙인다
        for item in body:
            if item[0] == "TABLE":
                sec.append(self._table(item[1]))
            else:
                ps, cs, text = item
                sec.append(self._p(ps, cs, text))
        for la in sec.iter(f"{{{HP}}}linesegarray"):
            la.getparent().remove(la)

        files = dict(self.files)
        decl = b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        files["Contents/header.xml"] = decl + etree.tostring(self.header, encoding="utf-8")
        files["Contents/section0.xml"] = decl + etree.tostring(sec, encoding="utf-8")
        hpf = files["Contents/content.hpf"].decode()
        hpf = hpf.replace("<opf:title/>", f"<opf:title>{title}</opf:title>")
        hpf = hpf.replace("synthetic-fixture-author", self.emp["author"])
        files["Contents/content.hpf"] = hpf.encode()
        files["Preview/PrvText.txt"] = "\r\n".join(
            [it[2] for it in body if it[0] != "TABLE"]).encode("utf-8")

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr(zipfile.ZipInfo("mimetype"), files.pop("mimetype"), compress_type=zipfile.ZIP_STORED)
            for name, data in files.items():
                z.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
        return buf.getvalue()


def main(out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(skeleton_path()) as z:
        skel = {n: z.read(n) for n in z.namelist()}
    index = []
    for emp in EMPLOYEES:
        for title, body in emp["docs"]:
            data = Builder(skel, emp).build(title, body)
            name = f"{emp['author']}_{re.sub(r'[^0-9A-Za-z가-힣.]+', '_', title).strip('_')}.hwpx"
            (out / name).write_bytes(data)
            index.append({"file": name, "author": emp["author"], "title": title})
            print(name, len(data))
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "docmaster/samples")
