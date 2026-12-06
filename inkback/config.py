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
DEFAULT_FAMILY_ID = os.getenv("INKBACK_DEFAULT_FAMILY", "p01")
DEFAULT_CHILD_AGE = int(os.getenv("INKBACK_DEFAULT_CHILD_AGE", "25"))

# 기억 DB (3단계 기억 검색). .env의 INKBACK_MEMORY_DB에 주소가 있으면 DB에서 찾고, 없으면 대역이 돈다.
# 주소는 memory_store.py가 쓸 때마다 읽는다 (테스트가 바꿔 끼울 수 있게). 자세한 것은 MEMORY_DB.md
SCHEMA_FILE = ROOT / "memory_store_schema.sql"
EMBED_MODEL = os.getenv("INKBACK_EMBED_MODEL", "BAAI/bge-m3")  # 처음 쓸 때 약 2.3GB를 내려받는다

# 사용할 Claude 모델. .env에서 바꿀 수 있다.
# GENERATE: 편지 읽기, 답장 쓰기 / VERIFY: 근거 검증 (가볍고 싼 모델)
GENERATE_MODEL = os.getenv("INKBACK_GENERATE_MODEL", "claude-opus-5-5")
VERIFY_MODEL = os.getenv("INKBACK_VERIFY_MODEL", "claude-haiku-5-5")

# 근거 검증(6단계)의 생각 깊이. 검증은 규칙을 꼼꼼히 지키는 일이라 high로 둔다 (가벼운 모델이라 비용은 작다)
VERIFY_EFFORT = os.getenv("INKBACK_VERIFY_EFFORT", "high")

# 아래 두 값은 새 실행의 기본값이다. 실행마다 request.json의 settings에 그대로 남고, studio에서 실행마다 바꿀 수 있다.

# 답장을 쓸 때 생각하는 깊이: low, medium, high, xhigh, max (높을수록 느리고 비싸다).
# 지금 모델은 temperature를 받지 않아서, 답장 품질은 이 값과 지시문으로 조절한다.
GENERATE_EFFORT = os.getenv("INKBACK_GENERATE_EFFORT", "high")

# 답장 지시문 템플릿 (prompting/ 안의 reply_*.txt 파일 이름). 예전 버전과 비교할 때 바꾼다.
# reply_v4: v3에 그 무렵 또래 말, 편지글로 쓰는 법을 더하고, 위로를 친구 말투로, 팩스 한 장 분량인 600~800자로 (prompting/README.md)
# reply_v3: v2를 부품(*_prompting.txt)으로 나눠 이어 붙이고, 위로하는 법(empathy_prompting.txt)을 더했다
# reply_v2: 답장 시점(그날), 그날 아는 사람, 그 나이의 말버릇, 그 무렵 세상까지 넣는다 / reply_v1: 페르소나, 말투, 카드만
PROMPT_TEMPLATE = os.getenv("INKBACK_PROMPT", "reply_v4.txt")


def has_api_key() -> bool:
    """API 키가 설정되어 있는지 확인한다. 키 값 자체는 절대 출력하지 않는다."""
    return bool(os.getenv("ANTHROPIC_API_KEY"))
