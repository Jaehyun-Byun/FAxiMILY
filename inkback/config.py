# (2026-11-29) @Jaehyun-Byun inkback 전체에서 쓰는 경로와 모델 설정을 한곳에 모은 파일입니다. 값은 .env에서 덮어쓸 수 있습니다.

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent

# .env 파일이 있으면 그 안의 값을 환경 변수로 읽어 온다 (API 키 등).
# override=True: 셸에 이미 같은 이름의 (빈) 환경 변수가 있어도 .env 값을 우선한다.
load_dotenv(ROOT / ".env", override=True)

# 폴더 위치
PROMPTING_DIR = ROOT / "prompting"  # Claude에게 주는 지시문 모음: 답장 지시서(reply_v*.txt)와 부품(*_prompting.txt). 안내는 prompting/README.md
DEMO_FAMILIES_DIR = ROOT / "Data_families(demo)"  # 시험용 가족 (Git에 올라간다)
REAL_FAMILIES_DIR = ROOT / "Data_families(real)"  # 진짜 가족. 모양은 Data_families(demo)/와 같고 Git에 올라가지 않는다
SAMPLE_LETTERS_DIR = ROOT / "Sample_input_letters"  # 시험 편지 (글 편지, 같은 이름의 사진을 두면 손글씨 사진 편지)
ERA_DIR = ROOT / "Data_era"  # 시대 사건과 시대 말 (모든 가족이 같이 쓴다)
OUT_DIR = ROOT / "out"  # 실행 결과 (Git에 올라가지 않는다)

# 새 답장 실행에서 가족과 자녀 나이를 따로 고르지 않았을 때 쓰는 기본 가정.
DEFAULT_FAMILY_ID = os.getenv("INKBACK_DEFAULT_FAMILY", "p01")  # 편지에 받는 사람 이름(미정이에게)이 있으면 그 가족으로 간다 (run_engine)
DEFAULT_CHILD_AGE = int(os.getenv("INKBACK_DEFAULT_CHILD_AGE", "25"))
# 편지를 쓰는 사람(서윤)의 생일 (2026-12-10). 어느 부모에게 보내든 나이는 이 생일로 센다: 2026년 12월이면 25살.
# 편지 끝 날짜가 2028년이면 27살, 2024년이면 23살이 되고, 같은 나이의 부모가 답한다 (run_engine, simulate)
WRITER_BIRTH_DATE = os.getenv("INKBACK_WRITER_BIRTH", "2001-03-06")
# 편지를 쓰는 사람(서윤)의 성별 (2026-12-10): "여자" 또는 "남자". 비우면 가족 데이터의 child_relation(딸, 아들)으로 정한다.
# 답장 지시문(v5)의 [받는 사람에게 맞추기]가 이 성별과 답장하는 부모의 성별(엄마, 아빠)로 말의 거리를 고른다
WRITER_GENDER = os.getenv("INKBACK_WRITER_GENDER", "").strip()

# 기억 DB (3단계 기억 검색). .env의 INKBACK_MEMORY_DB에 주소가 있으면 DB에서 찾고, 없으면 대역이 돈다.
# 주소는 memory_store.py가 쓸 때마다 읽는다 (테스트가 바꿔 끼울 수 있게). 자세한 것은 MEMORY_DB.md
SCHEMA_FILE = ROOT / "memory_store_schema.sql"
EMBED_MODEL = os.getenv("INKBACK_EMBED_MODEL", "BAAI/bge-m3")  # 처음 쓸 때 약 2.3GB를 내려받는다

# 사용할 Claude 모델. .env에서 바꿀 수 있다.
# GENERATE: 편지 읽기, 답장 쓰기 / VERIFY: 근거 검증 (가볍고 싼 모델) / REMEMBER: 편지 기억의 대화 카드 뽑기 (가볍고 싼 모델)
GENERATE_MODEL = os.getenv("INKBACK_GENERATE_MODEL", "claude-opus-5-5")
VERIFY_MODEL = os.getenv("INKBACK_VERIFY_MODEL", "claude-haiku-5-5")
REMEMBER_MODEL = os.getenv("INKBACK_REMEMBER_MODEL", "claude-haiku-5-5")

# 근거 검증(6단계)의 생각 깊이. 검증은 규칙을 꼼꼼히 지키는 일이라 high로 둔다 (가벼운 모델이라 비용은 작다)
VERIFY_EFFORT = os.getenv("INKBACK_VERIFY_EFFORT", "high")

# 아래 두 값은 새 실행의 기본값이다. 실행마다 request.json의 settings에 그대로 남고, studio에서 실행마다 바꿀 수 있다.

# 답장을 쓸 때 생각하는 깊이: low, medium, high, xhigh, max (높을수록 느리고 비싸다).
# 지금 모델은 temperature를 받지 않아서, 답장 품질은 이 값과 지시문으로 조절한다.
GENERATE_EFFORT = os.getenv("INKBACK_GENERATE_EFFORT", "high")

# 답장 지시문 템플릿 (prompting/ 안의 reply_*.txt 파일 이름). 예전 버전과 비교할 때 바꾼다.
# reply_v5: v4에 그 무렵 노래와 방송(가요 1위, 라디오 진행자, 드라마, 영화), 주고받은 편지 기억(처음 받은 편지의 놀람, 이어지는 대화), 사진 부록을 더했다
# reply_v4: v3에 그 무렵 또래 말, 편지글로 쓰는 법을 더하고, 위로를 친구 말투로, 팩스 한 장 분량인 600~800자로 (prompting/README.md)
# reply_v3: v2를 부품(*_prompting.txt)으로 나눠 이어 붙이고, 위로하는 법(empathy_prompting.txt)을 더했다
# reply_v2: 답장 시점(그날), 그날 아는 사람, 그 나이의 말버릇, 그 무렵 세상까지 넣는다 / reply_v1: 페르소나, 말투, 카드만
PROMPT_TEMPLATE = os.getenv("INKBACK_PROMPT", "reply_v5.txt")

# 주고받은 편지 (지시서 v5). 편지 묶음마다 out/threads/<묶음>/thread.json에 쌓인다 (원본). 기억 DB에는 검색용 사본
THREADS_DIR = OUT_DIR / "threads"

# 그 시절 사진 부록 (7단계). auto: 편지 몇 통에 한 번 / always: 늘 / never: 붙이지 않는다. 실행마다 settings.photo로 바꾼다
PHOTO_MODE = os.getenv("INKBACK_PHOTO", "always")  # 2026-12-11부터 기본은 always: 모든 답장에 그 시절 사진을 붙인다
PHOTO_EVERY = int(os.getenv("INKBACK_PHOTO_EVERY", "3"))  # auto일 때 대략 몇 통에 한 번 붙이나
# 사진을 그리는 이미지 모델 (Google Gemini API). .env에 GEMINI_API_KEY가 없으면 7단계 대역이 사진 자리를 그린다 (돈이 들지 않는다)
# gemini-nano-banana-2.1은 2026년 12월 문서가 권하는 모델이다 (1K 한 장 약 0.034달러). 예전 gemini-2.5-flash-image는 2027년 3월에 닫힌다
IMAGE_MODEL = os.getenv("INKBACK_IMAGE_MODEL", "gemini-nano-banana-2.1")
# 가족 폴더의 그 시절 부모 사진(looks_25.jpg 같은 파일)을 이미지 모델에 함께 보내 닮게 그릴까. on일 때만 보낸다.
# 진짜 가족의 사진이 Google로 나가므로 가족에게 쓰임새를 알리고 동의를 받은 뒤에만 켠다 (기본은 off)
PHOTO_REFERENCE = os.getenv("INKBACK_PHOTO_REFERENCE", "off").strip().lower() == "on"
# 편지지 (8단계, 2026-12-10). sheet: Gemini가 그린 시대별 빈 편지지(letter_papers/) / plain: 줄 없는 흰 종이(A4 복사지)에 검정 젤펜 / blank: 종이 결과 접힌 자국도 없는 완전 백지 (기본, 2026-12-10에 엄마 아빠 모두 이것으로 정했다) / drawn: 코드가 그린 편지지
PAPER = os.getenv("INKBACK_PAPER", "blank").strip().lower()
# 답장 그림(reply.jpg)의 색 (2026-12-10). 팩스는 흑백으로만 뽑히므로 기본은 흑백(gray). color면 편지지 색 그대로 둔다
REPLY_COLOR = os.getenv("INKBACK_REPLY_COLOR", "gray").strip().lower()
# 같은 편지지를 이어 쓰는 날수 (2026-12-10). 지난 답장과 이번 답장 사이(부모 쪽 날짜)가 이 안이면 같은 편지지, 넘으면 다른 편지지
PAPER_KEEP_DAYS = int(os.getenv("INKBACK_PAPER_KEEP_DAYS", "45"))
# 손글씨 다듬기 (가): 글꼴 손글씨를 Gemini로 볼펜 손글씨처럼 다듬는다 (장마다 약 0.04달러). Gemini 키가 없거나 가짜 모드면 하지 않는다
# 2026-12-10부터 기본은 off: 다듬으면 찐백지에 종이 결과 접힌 자국이 생겨 새하얀 종이가 회색이 된다. 켜려면 .env에 INKBACK_RESTYLE=on
RESTYLE = os.getenv("INKBACK_RESTYLE", "off").strip().lower() == "on"
RESTYLE_MIN_MATCH = float(os.getenv("INKBACK_RESTYLE_MIN_MATCH", "0.93"))  # 다듬은 글자를 다시 읽어 이만큼 같아야 쓴다


def has_api_key() -> bool:
    """API 키가 설정되어 있는지 확인한다. 키 값 자체는 절대 출력하지 않는다."""
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def has_image_key() -> bool:
    """사진 부록의 이미지 모델 키(.env의 GEMINI_API_KEY)가 있는지. 키 값은 출력하지 않는다."""
    return bool(os.getenv("GEMINI_API_KEY"))
