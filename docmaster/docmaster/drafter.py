"""주제에 맞는 문서 초안을 '그 직원의 문체'로 작성한다 (Claude API).

API 키가 없으면 대표 서식의 뼈대에 주제만 넣은 초안(자리표시 포함)을 돌려준다.
"""
from __future__ import annotations

import json
from datetime import date

from .analyzer import EmployeeProfile
from .composer import Block, template_blocks

DEFAULT_MODEL = "claude-opus-5-5"

DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "meta": {"type": "string"},
        "blocks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["item", "note", "body", "table", "figure"]},
                    "level": {"type": "integer"},
                    "text": {"type": "string"},
                    "rows": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
                },
                "required": ["kind", "level", "text", "rows"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "meta", "blocks"],
    "additionalProperties": False,
}

LENGTHS = {"반 쪽": "A4 반 쪽(본문 10줄 안팎)", "1쪽": "A4 1쪽(본문 20줄 안팎)",
           "2쪽": "A4 2쪽(본문 40줄 안팎)", "3쪽 이상": "A4 3쪽 이상(본문 60줄 이상)"}


class DraftError(RuntimeError):
    pass


def style_brief(profile: EmployeeProfile, include_examples: bool = True) -> str:
    """LLM 에게 줄 '작성 스타일 설명서'. 서식 수치는 빼고 구조·문체만 담는다."""
    s = profile.summary
    rep = profile.representative
    lines = [f"[작성자] {profile.name} (분석 문서 {s['doc_count']}건)"]
    lines.append("[문단 수준] 머리기호는 프로그램이 붙이므로 text 에는 기호·번호를 쓰지 마세요.")
    if rep.levels:
        all_examples = {lv["key"]: lv["examples"] for lv in s["levels"]}     # 모든 문서에서 번갈아 뽑은 예시
        for i, lv in enumerate(rep.levels, 1):
            role = "대제목(장 제목)" if i == 1 else ("핵심 항목" if i == 2 else "세부 내용")
            line = f"- level {i}: '{lv['label']}' {role}, 한 줄 평균 {lv['avg_len']}자"
            examples = all_examples.get(lv["key"]) or lv["examples"]
            if include_examples and examples:
                line += " / 예: " + " | ".join(examples[:3])
            if lv.get("emphasis", 0) >= 0.25:
                where = "문단 맨 앞 핵심어(괄호 표제 등)" if lv.get("emph_lead", 0) >= 0.5 else "문장 속 핵심어"
                line += f" / 강조: 이 수준 문단의 {round(lv['emphasis'] * 100)}%가 {where}를 굵게 씀"
                if include_examples and lv.get("emph_examples"):
                    line += " (예: " + ", ".join(lv["emph_examples"][:2]) + ")"
            lines.append(line)
    else:
        lines.append("- 머리기호 없이 일반 문단(body) 위주로 씁니다.")
    if rep.notes:
        lines.append(f"- note: '※' 참고 문단 (짧게, 필요할 때만)")
    if any(p.role == "body" for p in rep.paragraphs):
        lines.append("- body: 머리기호 없는 일반 문단")
    w = s["writing"]
    style = "개조식(명사형·'~함/~임' 종결)" if w["gaejosik_ratio"] >= 0.7 else (
        "서술식('~합니다/~입니다' 종결)" if w["gaejosik_ratio"] <= 0.3 else "개조식과 서술식 혼용")
    lines.append(f"[문체] {style}. 자주 쓰는 종결: " + ", ".join(f"{k} {v}회" for k, v in w["endings"].items()))
    lines.append(f"[문장 길이] 한 문단 평균 {w['avg_len']}자 — 이 길이를 넘기지 않게 간결하게.")
    if s["headings"]:
        lines.append("[자주 쓰는 대제목] " + ", ".join(h for h, _ in s["headings"]))
    if include_examples and s.get("phrases"):
        lines.append("[자주 쓰는 표현] " + ", ".join(s["phrases"]) + " — 주제에 맞으면 이 표현을 살려 쓰세요.")
    if include_examples and s.get("ending_words"):
        lines.append("[자주 쓰는 끝맺음 낱말] " + ", ".join(s["ending_words"]))
    lines.append("[대표 문서 흐름] " + " → ".join(h for h in rep.headings) if rep.headings else "")
    t = s["tables"]
    lines.append(f"[표] 문서당 평균 {t['per_doc']}개" + (" — 수치·비교·일정은 표로 정리하는 편" if t["per_doc"] >= 0.5 else
                                                     " — 표는 꼭 필요할 때만"))
    if any(p.role == "label" for p in rep.paragraphs):
        lines.append("[공문 형식] 기관명·수신·제목·붙임·발신명의 줄은 프로그램이 원본 양식대로 넣습니다. title 에 제목만, "
                     "blocks 에는 본문(1. 가. 1) 가) 수준)만 쓰고 '붙임'·'끝.' 문구는 쓰지 마세요.")
    fns = profile.summary.get("footnotes", {}).get("per_doc", 0)
    lines.append("[각주] " + (f"문서당 평균 {fns}개 — 출처·정의는 문장 뒤 [^각주 내용] 으로 각주를 다세요" if fns >= 0.5 else
                              "거의 쓰지 않음 — 출처는 ※ 참고 문단이나 괄호로 쓰고 [^ ] 각주는 쓰지 마세요"))
    figs = profile.summary.get("figures", {}).get("per_doc", 0)
    lines.append(f"[그림] 문서당 평균 {figs}개" + (" — 도식·사진 자리는 kind=figure 로 표시" if figs >= 0.5 else
                                              " — 그림은 거의 쓰지 않음, figure 블록을 쓰지 마세요"))
    lines.append(f"[작성 정보 줄] {'제목 아래에 날짜·부서를 적음' if any(p.role == 'meta' for p in rep.paragraphs) else '없음'}")
    return "\n".join(x for x in lines if x)


SYSTEM = """당신은 공공기관·기업의 내부 보고서를 쓰는 문서 작성 전문가입니다.
주어진 '작성 스타일 설명서'의 작성자가 직접 쓴 것처럼, 구조(문단 수준과 순서), 문체(종결 어미), 문장 길이, 표 사용 습관을 그대로 따라 문서 초안을 작성합니다.

규칙
- 출력은 지정된 JSON 형식만 씁니다.
- blocks 는 문서 순서대로 나열합니다. kind=item 은 level(1부터)을 반드시 지정하고, 다른 kind 의 level 은 1로 둡니다.
- text 에는 □, ○, -, Ⅰ., 1., 가. 같은 머리기호나 번호를 넣지 않습니다. 프로그램이 작성자의 기호를 붙입니다.
- kind=table 이면 rows 에 첫 행(머리글)부터 2차원 배열로 넣습니다. 다른 kind 의 rows 는 빈 배열입니다.
  · 표의 text 에는 단위 표기만 씁니다. 예: "(단위: 건, 억 원)". 단위가 없으면 빈 문자열.
  · 모든 행의 칸 수를 머리글과 같게 맞춥니다. 숫자 칸에는 단위를 붙여 씁니다(예: 420건, 35억 원, +3.2%p).
  · 같은 구분이 여러 행에 이어지면 첫 칸에 같은 값을 반복해 적습니다. 프로그램이 세로로 병합합니다.
  · 합계가 필요하면 마지막 행의 첫 칸을 '합계'로 하고, 합칠 값이 없는 칸은 빈 문자열로 둡니다.
  · 표 하나는 6열·10행 이내로, 긴 설명은 표 밖 문단으로 씁니다.
- 확인되지 않은 수치·고유명사는 지어내지 말고 '○○', '[확인 필요]' 처럼 자리표시로 남깁니다. 사용자가 준 사실은 정확히 반영합니다.
- 굵게 강조할 핵심어는 **핵심어** 처럼 별표 두 개로 감쌉니다. 스타일 설명서에 '강조' 습관이 적힌 수준에서만,
  그 비율만큼 쓰고, 강조 습관이 없는 수준에서는 쓰지 않습니다. 제목·표 안에서는 쓰지 않습니다.
- kind=figure 는 사진·도식·그래프가 들어갈 자리입니다. text 에 '그림 제목: 넣을 내용 설명'을 씁니다
  (예: "추진체계도: 진흥원 → 과학원 → 수요기업"). 스타일 설명서에 그림 습관이 있을 때만, 꼭 필요한 곳에 씁니다.
- meta 에는 작성 정보 줄(예: 날짜와 부서)을 쓰고, 작성자가 그런 줄을 쓰지 않으면 빈 문자열로 둡니다."""


def build_user_prompt(profile: EmployeeProfile, topic: str, request: str, length: str, dept: str,
                      include_examples: bool) -> str:
    today = date.today()
    parts = [
        "<작성_스타일_설명서>", style_brief(profile, include_examples), "</작성_스타일_설명서>",
        f"<주제>{topic.strip()}</주제>",
        f"<분량>{LENGTHS.get(length, length)}</분량>",
        f"<작성일>{today.year}. {today.month}. {today.day}.</작성일>",
    ]
    if dept.strip():
        parts.append(f"<작성부서>{dept.strip()}</작성부서>")
    if request.strip():
        parts.append(f"<요청사항_및_자료>\n{request.strip()}\n</요청사항_및_자료>")
    parts.append("위 작성자의 스타일로 이 주제의 문서 초안을 작성하세요.")
    return "\n".join(parts)


def draft_with_claude(profile: EmployeeProfile, topic: str, request: str = "", length: str = "1쪽",
                      dept: str = "", api_key: str | None = None, model: str = DEFAULT_MODEL,
                      include_examples: bool = True, client=None) -> list[Block]:
    import anthropic

    if client is None:
        client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    try:
        with client.beta.messages.stream(
            model=model,
            max_tokens=32000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": DRAFT_SCHEMA}},
            system=SYSTEM,
            messages=[{"role": "user", "content": build_user_prompt(profile, topic, request, length, dept,
                                                                    include_examples)}],
        ) as stream:
            message = stream.get_final_message()
    except anthropic.AuthenticationError as e:
        raise DraftError("API 키가 올바르지 않습니다. [설정]에서 키를 확인하세요.") from e
    except anthropic.PermissionDeniedError as e:
        raise DraftError("이 API 키로는 해당 모델을 쓸 수 없습니다.") from e
    except anthropic.RateLimitError as e:
        raise DraftError("요청이 많아 잠시 제한되었습니다. 1분 뒤 다시 시도하세요.") from e
    except anthropic.APIConnectionError as e:
        raise DraftError("Claude API 에 연결하지 못했습니다. 인터넷·사내 방화벽(api.anthropic.com)을 확인하세요.") from e
    except anthropic.APIStatusError as e:
        raise DraftError(f"Claude API 오류 ({e.status_code}): {e.message}") from e

    if message.stop_reason == "refusal":
        raise DraftError("요청한 주제로는 초안을 작성할 수 없다는 응답을 받았습니다. 주제를 바꿔 다시 시도하세요.")
    if message.stop_reason == "max_tokens":
        raise DraftError("초안이 너무 길어 중간에 끊겼습니다. 분량을 줄여 다시 시도하세요.")
    text = next((b.text for b in message.content if b.type == "text"), "")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise DraftError("초안 응답을 해석하지 못했습니다. 다시 시도하세요.") from e
    return blocks_from_json(data)


def blocks_from_json(data: dict) -> list[Block]:
    blocks = [Block("title", data.get("title", "").strip() or "[문서 제목]")]
    if data.get("meta", "").strip():
        blocks.append(Block("meta", data["meta"].strip()))
    for d in data.get("blocks", []):
        b = Block.from_dict(d)
        if b.kind == "table" and not b.rows:
            continue
        if b.kind != "table" and not b.text:
            continue
        blocks.append(b)
    return blocks


def offline_draft(profile: EmployeeProfile, topic: str, dept: str = "") -> list[Block]:
    """API 없이: 대표 서식 뼈대에 주제·작성 정보만 채운다."""
    blocks = template_blocks(profile.representative, keep_headings=True, title=topic.strip() or None)
    today = date.today()
    for b in blocks:
        if b.kind == "meta":
            b.text = f"{today.year}. {today.month}. {today.day}." + (f"  {dept.strip()}" if dept.strip() else "")
    return blocks



def rewrite_part(profile: EmployeeProfile, blocks: list[Block], start: int, end: int, instruction: str,
                 api_key: str | None = None, model: str = DEFAULT_MODEL, include_examples: bool = True,
                 client=None) -> list[Block]:
    """초안 중 [start, end) 부분만 그 직원 문체로 다시 쓴 블록들 (제목·작성 정보는 돌려주지 않는다)."""
    from .editmodel import blocks_as_text
    part = blocks[start:end]
    request = ("<현재_초안>\n" + blocks_as_text(blocks) + "\n</현재_초안>\n"
               f"위 초안의 [{start + 1}]~[{end}] 부분만 다시 쓰세요. 다른 부분과 이어지게 쓰고, "
               "blocks 에는 다시 쓴 부분만 넣으세요 (첫 블록은 원래처럼 대제목으로 시작). "
               f"title 에는 원래 제목을 그대로 쓰세요.\n<고쳐쓰기_요청>{instruction.strip() or '더 간결하고 명확하게'}</고쳐쓰기_요청>")
    title = next((b.text for b in blocks if b.kind == "title"), "")
    new = draft_with_claude(profile, title, request, "1쪽", "", api_key=api_key, model=model,
                            include_examples=include_examples, client=client)
    out = [b for b in new if b.kind not in ("title", "meta")]
    if part and part[0].page_break and out:
        out[0].page_break = True
    return out or part
