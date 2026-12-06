# (2026-12-04) @Jaehyun-Byun studio의 편지 쓰기 탭: 가족을 고르고 편지를 쓰면 엔진을 끝까지 돌려, 답장을 편지 모양과 자동 점검으로 보여 줍니다.

"""
편지 쓰기 탭

왼쪽    가족, 자녀 나이, 편지, 가짜 모드를 고르고 '답장 받기'
오른쪽  방금 받은 답장 (편지 모양), 자동 점검, 근거 검증이 고친 문장, 기록. 단계마다 보려면 '단계 보기에서 열기'
"""

import re

import streamlit as st

import answer_moment
import reply_checks
import reply_jpg
import config
import materials_loader
import run_engine
import run_folder
import data_shapes
from steps import ALL_STEPS, step7_render_handwriting
from steps import step2_decide_parent_age


def as_markdown(text: str) -> str:
    """편지 글을 그대로 보이게: 마크다운 기호를 풀고, 줄바꿈을 지킨다."""
    return re.sub(r"([\\`*_~\[\]#>|$])", r"\\\1", text).replace("\n", "  \n")


def show_fixes(reply: data_shapes.Reply) -> None:
    """6단계 근거 검증이 고친 문장(전과 후, 까닭)과 못 고친 것. 고친 것도 경고도 없으면 접어 둔 한 줄만."""
    label = f"근거 검증: 고친 문장 {len(reply.fixes)}, 경고 {len(reply.warnings)}"
    with st.expander(label, expanded=bool(reply.warnings)):
        if not reply.fixes and not reply.warnings:
            st.caption("초안에서 고칠 문장을 찾지 못했다.")
        for fix in reply.fixes:
            after = as_markdown(fix.after) if fix.after else "(지움)"
            st.markdown(f"- ~~{as_markdown(fix.before)}~~ → {after}  \n  {as_markdown(fix.why)}")
        for warning in reply.warnings:
            st.warning(warning)


def show_reply(run_dir) -> None:
    """답장을 편지 모양으로, 그 아래 자동 점검과 기록. 중간에 멈췄으면 멈춘 곳과 까닭."""
    log = run_folder.read(run_dir, "run.json")
    for step in ALL_STEPS:
        entry = log.steps.get(str(step.STEP))
        if entry is None or entry.status != "done":
            why = entry.message if entry else "아직 돌지 않았다"
            st.error(f"{step.STEP}. {step.NAME}에서 멈췄다: {why}")
            break
    else:
        with st.container(border=True):
            st.markdown(as_markdown(step7_render_handwriting.compose(run_dir)))
        marks = [
            f":{'green' if result.ok else 'red'}-background[{'○' if result.ok else '×'} {as_markdown(result.label)}]"
            for result in reply_checks.check(run_dir)
        ]
        st.markdown("점검  " + "  ".join(marks))
        show_fixes(run_folder.read(run_dir, "reply.json"))
        jpg = run_dir / reply_jpg.FILENAME
        if jpg.is_file():
            with st.expander(f"답장 이미지 ({jpg.name})"):
                st.image(str(jpg), width="stretch")
            st.download_button(
                "답장 JPG 저장",
                jpg.read_bytes(),
                file_name=f"{run_dir.name}.jpg",
                mime="image/jpeg",
                key=f"dljpg_{run_dir.name}",
            )
    st.caption(f"기록: {run_folder.summary(run_dir)}  |  {run_dir.name}")
    if st.button("단계 보기에서 열기", help="이 실행을 단계마다 보고, 결과 파일을 고친다"):
        st.session_state["run"] = run_dir.name
        st.switch_page("studio_tabs/tab2_step_by_step.py")


st.title("편지 쓰기")
family_ids = materials_loader.list_families()
if not family_ids:
    st.info("Data_families(demo)/에 가족이 없다")
    st.stop()

left, right = st.columns([2, 3], gap="large")
with left:
    try:
        default_family_index = family_ids.index(config.DEFAULT_FAMILY_ID) if config.DEFAULT_FAMILY_ID in family_ids else 0
        family = materials_loader.load_family(
            st.selectbox("가족", family_ids, index=default_family_index, format_func=materials_loader.family_label)
        )
    except (OSError, ValueError) as error:
        st.error(str(error))
        st.stop()
    age = int(st.number_input("자녀 나이", min_value=1, max_value=130, value=config.DEFAULT_CHILD_AGE))
    persona = step2_decide_parent_age.decide(family, age)
    moment = f": {persona.moment}" if persona.moment else ""  # 답장 시점(스냅샷)의 한 줄, 예: 지훈이를 낳고 엿새째
    st.caption(f"→ {answer_moment.when(persona)}, {persona.parent_age}살의 {family.parent_name} ({persona.mode} 모드){moment}")
    text = st.text_area(f"{family.child_name}의 편지", height=220, placeholder=f"{family.relation}, ...")
    fake = st.toggle("가짜 모드 (Claude 대신 예시 답, 무료)", value=not config.has_api_key())
    if not fake and not config.has_api_key():
        st.warning("API 키가 없다. inkback\\.env에 넣거나 가짜 모드를 켠다.")

    if st.button("답장 받기", type="primary", width="stretch"):
        settings = data_shapes.Settings(fake=fake)
        request = data_shapes.Request(family_id=family.family_id, child_age=age, source="studio", settings=settings)
        try:
            run_dir = run_folder.create(request, family, letter_text=text)
        except (OSError, ValueError) as error:
            st.error(str(error))
        else:
            with st.spinner("답장을 쓰는 중..."):
                run_engine.run(run_dir)
            st.session_state["letter_run"] = run_dir.name

with right:
    name = st.session_state.get("letter_run")
    if name and (run_folder.RUNS_DIR / name).is_dir():
        show_reply(run_folder.RUNS_DIR / name)
    else:
        st.info("편지를 쓰고 '답장 받기'를 누르면 답장이 여기 나온다.")
