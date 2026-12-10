# (2026-11-29) @Jaehyun-Byun 6단계 근거 검증: 답장 초안에서 근거 없는 사실, 답장 시점 뒤의 일, 그때 없던 말, 아직 모르는 사람을 찾아 그 문장만 고치거나 지운다. 개발 3단계에서 구현했습니다.

"""
6. 근거 검증

하는 일: 초안에서 근거 없는 사실, 답장 시점 뒤의 일, 그때 없던 말, 아직 모르는 사람을 찾아 고치거나 지운다
도구:    시대 말과 사람 점검(answer_moment.py, 무료) + Claude API (가벼운 모델 config.VERIFY_MODEL, 구조화 출력)
받는 것: 실행 폴더의 family.json (사람), persona.json (답장 시점), memories.json (넘긴 카드),
         prompt.txt (답장을 쓴 쪽이 받은 사실 전부), draft.json (초안)
만드는 것: 실행 폴더의 reply.json (고친 답장 + 무엇을 왜 고쳤는지 + 못 고친 것)

순서
  1. 코드가 먼저 찾는다 (무료, 늘 같은 답): 그날 아직 없던 말(Data_era/era_terms.json),
     아직 만나지 않은 사람(people.json의 names), 넘기지 않은 카드 id
  2. 가벼운 Claude가 4단계 지시문(prompt.txt)만 근거 삼아 초안을 읽고, 문제 문장과 바꿀 문장을 낸다
     (검증 규칙: prompting/fact_check_prompting.txt).
     1에서 찾은 것은 "이미 찾은 문제"로 함께 보내 반드시 고치게 한다
  3. 코드가 그 문장만 바꾼다. 나머지 글자는 초안 그대로다 (말투를 다듬지 않는다)
     초안에서 찾지 못한 문장, 지우라고 한 P.S.는 바꾸지 않고 경고로 남긴다
  4. 고친 답장을 1로 한 번 더 본다. 남은 문제는 경고로 남긴다 (studio, simulate가 보여 주고 사람이 고친다)

가짜 모드에서는 Claude가 "문제 없음"이라고 답한 것으로 친다 (1의 점검은 그대로 돌고, 걸린 것은 경고로 남는다).
"""

import re
from pathlib import Path

import answer_moment
import claude_api
import config
import materials_loader
import run_folder
import data_shapes

STEP = 6
NAME = "근거 검증"
DOES = "초안에서 근거 없는 사실, 답장 시점 뒤의 일, 그때 없던 말을 찾아 고치거나 지운다"
TOOL = "시대 말 점검 + Claude API (가벼운 모델)"
INPUTS = ("family.json", "persona.json", "memories.json", "prompt.txt", "draft.json")
OUTPUT = "reply.json"
PHASE = 3  # 개발 몇 단계에서 만드는지

# 검증하는 Claude에게 주는 규칙(system). 글은 prompting/ 안의 파일에 있고, 검증할 때마다 새로 읽는다 (고치면 바로 쓴다).
# 답장 지시문(prompt.txt)과 초안은 user 메시지로 보낸다
RULES_FILE = "fact_check_prompting.txt"

# 결과 예시: studio의 "예시로 채우기"에 쓴다 (가짜 모드는 초안을 고치지 않고 넘긴다)
EXAMPLE = {
    "body": "민지야, 나도 요즘 은행 원서를 여섯 번이나 떨어졌어...",
    "ps": "너는 요즘 밥은 잘 챙겨 먹고 다니니?",
    "cited": ["m_017"],
    "removed": ["은행 앞 분식집에서 혼자 울었던 것 같아."],
    "fixes": [{"before": "은행 앞 분식집에서 혼자 울었던 것 같아.", "after": "", "why": "근거 없음: 기억 카드에 없는 장소와 일"}],
    "warnings": [],
}


def run(run_dir: Path) -> Path:
    """INPUTS를 읽어 OUTPUT을 만들고 그 경로를 돌려준다."""
    family = run_folder.read(run_dir, "family.json")
    persona = run_folder.read(run_dir, "persona.json")
    memories = run_folder.read(run_dir, "memories.json")
    draft = run_folder.read(run_dir, "draft.json")

    found = find_problems(draft.body + "\n" + draft.ps, family, persona)
    verdict = claude_api.parse(
        model=config.VERIFY_MODEL,
        system=materials_loader.prompt_text(RULES_FILE),
        user=_ask(run_folder.read(run_dir, "prompt.txt"), draft, found, persona),
        output_format=data_shapes.Verdict,
        example={"problems": [], "cited": draft.cited},  # 가짜 모드: 문제 없음
        effort=config.VERIFY_EFFORT,
    )
    reply = apply(draft, verdict, given=[card.id for card in memories.top_k], address=family.voice.address)
    left = find_problems(reply.body + "\n" + reply.ps, family, persona)
    reply.warnings += [f"고친 뒤에도 남음: {problem}" for problem in left]
    if reply.photo_scene or reply.photo_caption:  # 사진 칸(v5)은 고치지 않고, 그때 없던 말과 모르는 사람만 경고로 남긴다
        reply.warnings += [f"사진 칸: {problem}" for problem in find_problems(reply.photo_scene + "\n" + reply.photo_caption, family, persona)]
    return run_folder.write(run_dir, OUTPUT, reply)


def find_problems(text: str, family: data_shapes.Family, persona: data_shapes.Persona) -> list[str]:
    """코드로 찾는 문제 (늘 같은 답): 그날 아직 없던 말, 아직 만나지 않은 사람. 사람이 읽는 한 줄씩."""
    day, when = answer_moment.cutoff(persona), answer_moment.when(persona)
    problems = []
    for late in answer_moment.late_words(text, day):
        line = f"시대에 없던 말 {late.quoted()}: {when}에는 아직 없다"
        problems.append(line + (f" (그때 쓰던 것: {', '.join(late.instead)})" if late.instead else ""))
    for name in answer_moment.unknown_names(text, family, day):
        problems.append(f'모르는 사람 "{name}": {when}에는 아직 만나지 않았다')
    return problems


def apply(draft: data_shapes.Draft, verdict: data_shapes.Verdict, *, given: list[str], address: str) -> data_shapes.Reply:
    """검증 결과의 문제 문장만 바꿔 답장을 만든다. 바꾼 것은 fixes(지운 것은 removed에도)에, 못 바꾼 것은 warnings에 남는다.

    cited: 고친 문장이 없으면 초안의 것, 있으면 검증이 다시 센 것. 어느 쪽이든 3단계가 넘기지 않은 카드는 뺀다.
    """
    body, ps = draft.body, draft.ps
    fixes: list[data_shapes.Fix] = []
    warnings: list[str] = []
    for problem in verdict.problems:
        quote, fix = problem.quote.strip(), problem.fix.strip()
        why = f"{problem.kind}: {problem.why}".rstrip(": ")
        if quote and (quote == fix or any(done.before == quote for done in fixes)):
            continue  # 바꿀 것이 없거나, 같은 문장을 두 번 짚었다
        if quote and quote in body:
            body = _replace(body, quote, fix)
        elif quote and quote in ps:
            if not fix:
                warnings.append(f"P.S.는 지우지 않고 남겼다: {quote} ({why})")
                continue
            ps = ps.replace(quote, fix, 1)
        else:
            warnings.append(f"초안에서 찾지 못해 고치지 못했다: {quote or '(빈 문장)'} ({why})")
            continue
        fixes.append(data_shapes.Fix(before=quote, after=fix, why=why))

    if draft.body.startswith(address) and not body.startswith(address):
        # 첫 문장을 지우다 호칭까지 지웠으면 되살린다. "서윤에게"는 한 줄로 따로 쓴다 (2026-12-10)
        body = f"{address}\n{body}" if address.endswith("에게") else f"{address}, {body}"

    cited = verdict.cited if fixes else draft.cited
    dropped = [card_id for card_id in cited if card_id not in given]
    if dropped:
        warnings.append(f"넘기지 않은 카드 {', '.join(dropped)}를 cited에서 뺐다")
    return data_shapes.Reply(
        body=body,
        ps=ps,
        photo_caption=draft.photo_caption,  # 사진 칸은 검증하지 않고 그대로 넘긴다 (7단계 사진 부록이 쓴다)
        photo_scene=draft.photo_scene,
        cited=[card_id for card_id in dict.fromkeys(cited) if card_id in given],
        removed=[fix.before for fix in fixes if not fix.after],
        fixes=fixes,
        warnings=warnings,
    )


def _ask(prompt: str, draft: data_shapes.Draft, found: list[str], persona: data_shapes.Persona) -> str:
    """검증하는 Claude에게 보내는 user 메시지: 답장 시점, 답장 지시문, 초안, 코드가 이미 찾은 문제."""
    return "\n".join(
        [
            f"[답장 시점]\n{answer_moment.when(persona)} ({persona.mode} 모드)",
            "",
            f"[답장 지시문]\n{prompt.strip()}",
            "",
            "[초안]",
            f"본문:\n{draft.body.strip()}",
            "",
            *([f"P.S. {draft.ps.strip()}", ""] if draft.ps.strip() else []),
            f"꺼낸 카드: {', '.join(draft.cited) or '없음'}",
            "",
            "[이미 찾은 문제] 코드가 찾았다. 반드시 고친다",
            *([f"- {problem}" for problem in found] or ["없음"]),
        ]
    )


def _replace(text: str, quote: str, fix: str) -> str:
    """quote 한 곳을 fix로 바꾼다. 지웠으면(fix가 비면) 남은 빈칸과 빈 줄을 정리한다."""
    text = text.replace(quote, fix, 1)
    if fix:
        return text
    lines = [re.sub(r" {2,}", " ", line).strip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
