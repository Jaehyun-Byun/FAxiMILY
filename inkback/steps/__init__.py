# (2026-11-29) @Jaehyun-Byun 답장 생성 엔진의 단계 모듈(지금 9단계)을 순서대로 모아 둔 패키지입니다. 단계 하나가 파일 하나이고, 모두 아래 약속을 지킵니다.

"""
단계 약속

모든 단계 파일은 아래 이름을 갖는다. studio, run_engine, 테스트는 이 이름만 보고 단계를 다룬다.
  STEP     몇 번째 단계인가 (1~9)
  NAME     화면에 보이는 이름
  DOES     하는 일 한 줄
  TOOL     쓰는 도구
  INPUTS   실행 폴더에서 읽는 파일들 ("a|b"는 둘 중 하나)
  OUTPUT   실행 폴더에 만드는 파일
  PHASE    개발 몇 단계에서 만드는가
  EXAMPLE  결과 예시. studio의 "예시로 채우기"와 가짜 모드의 Claude 답으로 쓴다. 모양은 data_shapes.RUN_FILES를 따른다
  run(run_dir)  INPUTS를 읽어 OUTPUT을 만들고 그 경로를 돌려준다. 아직 못 만들었으면 NotImplementedError

아직 없는 단계는 대역을 둘 수 있다.
  stand_in(run_dir)  run이 NotImplementedError를 던지면 대신 돌아 간단한 결과를 만든다. 설명 첫 줄이 화면에 나온다
                     진짜 run을 만들면 stand_in만 지운다. 대역이 돌았는지는 run.json에 남는다

읽는 파일은 부르는 쪽이 넣은 파일(data_shapes.CALLER_FILES)이거나 앞 단계의 OUTPUT이어야 한다 (tests/test_contract.py가 확인).
"""

import ast
import inspect
import textwrap

from steps import (
    step1_read_child_letter,
    step2_decide_parent_age,
    step3_search_memories,
    step4_build_prompt,
    step5_write_reply,
    step6_check_facts,
    step7_attach_photo,
    step8_render_handwriting,
    step9_remember_letters,
)

ALL_STEPS = [
    step1_read_child_letter,
    step2_decide_parent_age,
    step3_search_memories,
    step4_build_prompt,
    step5_write_reply,
    step6_check_facts,
    step7_attach_photo,
    step8_render_handwriting,
    step9_remember_letters,
]


def is_stub(step) -> bool:
    """run이 NotImplementedError 한 줄뿐인, 아직 하나도 만들지 않은 단계인지 본다."""
    func = ast.parse(textwrap.dedent(inspect.getsource(step.run))).body[0]
    body = [node for node in func.body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))]
    return len(body) == 1 and isinstance(body[0], ast.Raise) and "NotImplementedError" in ast.unparse(body[0])
