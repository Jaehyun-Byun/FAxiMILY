# (2026-11-29) @Jaehyun-Byun 2단계 Persona 판정: 자녀 나이와 부모 생년으로 몇 년도, 몇 살의 부모인지 계산하고, 그 나이의 스냅샷이 있으면 어느 날의 부모인지(답장 시점)도 정한다. 개발 1단계에서 구현합니다.

"""
2. Persona 판정

하는 일: 자녀 나이와 부모 생년으로 몇 년도, 몇 살, 어느 날의 부모인지 정한다
도구:    Python 규칙 코드
받는 것: 실행 폴더의 request.json (자녀 나이, 보낸 날), family.json (부모 생일, 떠난 나이, 나이 스냅샷),
         history.json (같은 묶음으로 앞서 주고받은 편지)
만드는 것: 실행 폴더의 persona.json

답장 시점 (as_of)
  가족에게 그 나이의 스냅샷(snapshots.json)이 있으면, 그 날짜를 사는 부모가 답한다. 그 부모는 이날까지의 일만 안다.
  예: 1971년생 이순영의 26살 스냅샷은 1997-09-09 "서윤이를 낳고 엿새째". 두 달 뒤의 IMF와 이듬해의 실직은 아직 모른다.
  스냅샷이 없으면 as_of를 비운다. 3단계는 그 나이까지의 카드를 아는 것으로 본다.

이어지는 편지 (지시서 v5, continue_thread)
  같은 묶음으로 편지를 이어 보내면, 부모의 시간도 자녀의 시간만큼 흐른다.
  같은 나이로 처음 보낸 편지에서 30일 뒤에 보낸 편지는, 스냅샷 날짜에서 30일 뒤의 부모가 받는다.
  나이가 바뀌지 않도록 그해 12월 31일을 넘지 않고, 앞의 답장보다 이른 날로 돌아가지도 않는다.
  예: 이순영 26살(1997-09-09)에게 70일에 걸쳐 편지를 이어 보내면, 마지막 답장은 1997-11-18의 이순영이 쓴다.
"""

from datetime import date, timedelta
from pathlib import Path

import run_folder
import data_shapes

STEP = 2
NAME = "Persona 판정"
DOES = "자녀 나이와 부모 생년으로 몇 년도, 몇 살, 어느 날의 부모인지 정한다"
TOOL = "Python 규칙 코드"
INPUTS = ("request.json", "family.json", "history.json")
OUTPUT = "persona.json"
PHASE = 1  # 개발 몇 단계에서 만드는지

# 아직 없는 단계를 대신할 결과 예시 (studio의 "예시로 채우기")
EXAMPLE = {"family_id": "p99", "child_name": "민지", "child_age": 25, "parent_age": 25, "year": 1990, "mode": "기억"}


def run(run_dir: Path) -> Path:
    """INPUTS를 읽어 OUTPUT을 만들고 그 경로를 돌려준다."""
    request = run_folder.read(run_dir, "request.json")
    family = run_folder.read(run_dir, "family.json")
    history = run_folder.read(run_dir, "history.json")
    persona = continue_thread(decide(family, request.child_age), history, request.sent_on)
    return run_folder.write(run_dir, OUTPUT, persona)


def decide(family: data_shapes.Family, child_age: int) -> data_shapes.Persona:
    """같은 나이 규칙: 자녀가 몇 살이든, 답장은 그 나이였던 해의 부모가 쓴다. 그 나이의 스냅샷이 있으면 그날의 부모다."""
    # 자녀 나이가 부모가 산 나이보다 많으면 "가정" 모드(살아 있었다면)로 쓴다
    mode = "가정" if family.death_age is not None and child_age > family.death_age else "기억"
    snapshot = family.snapshot_at(child_age)
    return data_shapes.Persona(
        family_id=family.family_id,
        child_name=family.child_name,
        child_age=child_age,
        parent_age=child_age,
        year=family.parent_birth_date.year + child_age - 1,
        mode=mode,
        as_of=snapshot.as_of if snapshot else None,
        moment=snapshot.title if snapshot else "",
    )


def continue_thread(persona: data_shapes.Persona, history: data_shapes.History, sent_on: date) -> data_shapes.Persona:
    """이어지는 편지면 답장 시점도 자녀가 기다린 날만큼 흐른다. 처음 편지이거나 스냅샷이 없으면(as_of가 비면) 그대로."""
    if not history.exchanges or persona.as_of is None:
        return persona
    same_age = [exchange for exchange in history.exchanges if exchange.parent_age == persona.parent_age]
    day = persona.as_of
    if same_age:
        day += timedelta(days=max((sent_on - same_age[0].sent_on).days, 0))
    known = [exchange.as_of for exchange in same_age if exchange.as_of]
    if known:
        day = max(day, max(known))  # 같은 나이에 쓴 앞의 답장보다 이른 날로 돌아가지 않는다 (편지 끝 날짜로 나이가 바뀌면 그 나이의 날을 따른다)
    day = min(day, date(persona.year, 12, 31))  # 해가 바뀌면 나이가 바뀐다 (나이는 연도 차이로 센다)
    return persona.model_copy(update={"as_of": day})
