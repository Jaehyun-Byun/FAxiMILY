# (2026-11-29) @Jaehyun-Byun 5단계 답장 생성: 지시문대로 부모의 말투로 답장을 쓴다. 개발 1단계에서 구현했고, Claude 부르기는 claude_api.py에 맡깁니다.

"""
5. 답장 생성

하는 일: 지시문대로 부모의 말투로 답장을 쓴다
도구:    Claude API (구조화 출력으로 body, ps, cited, photo_caption, photo_scene 모양을 보장)
받는 것: 실행 폴더의 request.json (생각 깊이), prompt.txt
만드는 것: 실행 폴더의 draft.json

지시문이 쓰라고 하지 않은 칸은 비운다: [출력 형식]에 "- ps:"가 없으면(v4, v5) ps를,
"- photo_scene:"이 없으면(사진을 붙이지 않는 답장) photo_scene과 photo_caption을.
"""

from pathlib import Path

import claude_api
import config
import reply_checks
import run_folder
import data_shapes

STEP = 5
NAME = "답장 생성"
DOES = "지시문대로 부모의 말투로 답장을 쓴다"
TOOL = "Claude API"
INPUTS = ("request.json", "prompt.txt")
OUTPUT = "draft.json"
PHASE = 1  # 개발 몇 단계에서 만드는지

# 지시문(prompt.txt)은 system으로 보내고, user 메시지는 이 한 줄만 보낸다
ASK = "[자녀 편지]에 답장을 써 줘."

# 결과 예시: studio의 "예시로 채우기"와 가짜 모드의 답으로 쓴다.
# 지금은 시험 전용인 tests/fixtures/families/p99_박선영(그때 p01)과 s01 편지로 실제로 받은 답장이다 (2026-12-03)
EXAMPLE = {
    "body": (
        "민지야, 잠이 안 온다니 엄마 마음이 다 짠허다. 원서를 몇 번이나 떨어졌는지 모르겠다고 했지. 괜찮아, 천천히 해. 늦는다고 지는 거 아니거든.\n\n"
        "엄마도 그래. 지금 은행 원서만 여섯 번째 떨어졌어. 신림동 자취방에 혼자 누워서 천장만 보다가 날 새는 밤도 많아. 그러니께 너 잠 못 자는 거, 엄마는 알 것 같아.\n\n"
        "얼마 전 면접 날엔 비가 왔어. 구두가 다 젖어서 발이 시린디, 그래도 들어가서 웃고 나왔지. 나오면서 생각했어. 젖은 구두로도 걸어지긴 하는구나 하고.\n\n"
        "엄마가 버티는 건 은정이 덕이 커. 매일 전화해서 별것 아닌 얘기로 웃다 보면 그날 떨어진 것도 좀 가벼워지거든. 민지야, 너도 혼자 끙끙 앓지 말고 누구한테든 말 좀 혀.\n\n"
        "밥은 꼭 챙겨 먹어. 잠 안 오면 그냥 누워만 있어도 돼. 몸이 쉬면 마음도 따라 쉬는 것 같아. 엄마는 그해를 버티기만 해도 잘한 거라고 생각혀. 너도 그래."
    ),
    "ps": "민지야, 너는 엄마 닮아서 걱정 많은 애로 컸니?",
    "cited": ["m_017", "m_021", "m_009"],
    # 사진을 붙이는 답장(v5)에서만 남는다. 아니면 run이 비운다
    "photo_scene": "신림동 자취방 창가 책상 앞에서 하늘색 니트를 입고 원서 봉투를 든 채 웃고 있다. 책상에는 카세트 라디오와 공책이 놓여 있다.",
    "photo_caption": "1990년 가을, 자취방에서. 원서 쓰다 말고 은정이가 찍어 줌",
}


def run(run_dir: Path) -> Path:
    """INPUTS를 읽어 OUTPUT을 만들고 그 경로를 돌려준다."""
    request = run_folder.read(run_dir, "request.json")
    prompt = run_folder.read(run_dir, "prompt.txt")
    draft = claude_api.parse(
        model=config.GENERATE_MODEL,
        system=prompt,
        user=ASK,
        output_format=data_shapes.Draft,
        example=EXAMPLE,
        effort=request.settings.effort,
    )
    if not reply_checks.asks_ps(prompt):
        # 지시서 v4는 P.S.를 쓰지 않는다 (2026-12-05). Claude가 그래도 채웠거나 가짜 모드 예시에 있으면 비운다
        draft = draft.model_copy(update={"ps": ""})
    if not reply_checks.asks_photo(prompt):
        # 사진을 붙이지 않는 답장이다 (v1~v4, 또는 v5에서 4단계가 사진을 고르지 않았다)
        draft = draft.model_copy(update={"photo_scene": "", "photo_caption": ""})
    return run_folder.write(run_dir, OUTPUT, draft)
