# (2026-11-29) @Jaehyun-Byun studio의 단계 보기 탭: 가족과 편지를 골라 실행을 만들고, 단계(지금 9단계)를 하나씩 돌리며 결과 파일을 보고 고칠 수 있는 개발용 화면입니다.

"""
단계 보기 탭

왼쪽    새 실행 만들기 (시험 편지, 직접 쓰기, 사진 올리기), 실행 기록 고르기
        설정에서 지시서, 생각 깊이, 가짜 모드, 편지 묶음(비우면 한 번짜리 편지), 그 시절 사진 붙이기를 고른다
가운데  주문서와 들어온 편지, 진행 상황, 단계마다 실행 버튼과 결과 (예시로 채우기, 고쳐 저장, 지우기)
        7단계 사진 부록은 photo.jpg를, 8단계 손글씨 렌더는 reply.jpg와 팩스 파일(fax_out.tiff) 받기를 같이 보여 준다

화면은 실행 폴더를 보여 주고 고칠 뿐이다. 단계 실행은 run_engine.py와 run_folder.py에 맡긴다.
"""

from pathlib import Path
from typing import get_args

import streamlit as st

import answer_moment
import claude_api
import config
import fax_tiff
import letter_thread
import materials_loader
import reply_jpg
import run_engine
import run_folder
import data_shapes
from steps import ALL_STEPS, is_stub
from steps import step2_decide_parent_age, step7_attach_photo

PHOTO_MODES = ["auto", "always", "never"]  # 그 시절 사진 붙이기: 가끔(몇 통에 한 번), 늘, 붙이지 않음

TEXT_TYPES = {".json", ".txt", ".md"}
IMAGE_TYPES = {".png", ".jpg", ".jpeg"}
BADGE = {
    "done": ":green-background[완료]",
    "stand_in": ":blue-background[대역]",
    "waiting": ":gray-background[대기]",
    "not_built": ":orange-background[미구현]",
    "missing_input": ":orange-background[입력 없음]",
    "error": ":red-background[오류]",
}
NOTICE = {"done": st.success, "not_built": st.warning, "missing_input": st.warning, "error": st.error}


# ---------------- 왼쪽: 새 실행 만들기 ----------------


def new_run_form() -> None:
    """시험 편지, 직접 쓴 글, 사진 중 하나로 새 실행 폴더를 만든다."""
    source = st.radio("편지", ["시험 편지", "직접 쓰기", "사진 올리기"], horizontal=True)
    letter, text, upload = None, "", None
    try:
        if source == "시험 편지":
            paths = materials_loader.list_letters()
            if not paths:
                st.info("Sample_input_letters/에 시험 편지가 없다")
                return
            letter = materials_loader.load_letter(st.selectbox("시험 편지", paths, format_func=lambda path: path.stem))
            family = materials_loader.load_family(letter.family_id)
            age = letter.child_age
            st.caption(letter.text.replace("\n", "  \n") if letter.text else "(사진만 있는 편지)")
        else:
            family_ids = materials_loader.list_families()
            if not family_ids:
                st.info("Data_families(demo)/에 가족이 없다")
                return
            default_family_index = family_ids.index(config.DEFAULT_FAMILY_ID) if config.DEFAULT_FAMILY_ID in family_ids else 0
            family = materials_loader.load_family(
                st.selectbox("가족", family_ids, index=default_family_index, format_func=materials_loader.family_label)
            )
            age = config.DEFAULT_CHILD_AGE
            if source == "직접 쓰기":
                text = st.text_area("편지 내용", height=150)
            else:
                upload = st.file_uploader("편지 사진", type=[suffix.lstrip(".") for suffix in data_shapes.FAX_SUFFIXES])
    except (OSError, ValueError) as error:
        st.error(str(error))
        return

    child_age = int(st.number_input("자녀 나이", min_value=1, max_value=130, value=age))
    persona = step2_decide_parent_age.decide(family, child_age)
    moment = f": {persona.moment}" if persona.moment else ""  # 답장 시점(스냅샷)의 한 줄, 예: 지훈이를 낳고 엿새째
    st.caption(f"→ {answer_moment.when(persona)}, {persona.parent_age}살의 {family.parent_name} ({persona.mode} 모드){moment}")

    use_photo = False
    if letter is not None and letter.photo is not None and letter.text:
        use_photo = st.checkbox("글 대신 사진으로 넣기 (1단계 사진 읽기 시험)")

    with st.expander("설정"):
        prompts = materials_loader.reply_prompts()  # prompting/ 안의 reply_*.txt
        reply_prompt = st.selectbox(
            "답장 지시서", prompts, index=prompts.index(config.PROMPT_TEMPLATE) if config.PROMPT_TEMPLATE in prompts else 0
        )
        efforts = list(get_args(data_shapes.Effort))
        effort = st.select_slider(
            "생각 깊이", efforts, value=config.GENERATE_EFFORT if config.GENERATE_EFFORT in efforts else "high"
        )
        fake = st.toggle("가짜 모드 (Claude 대신 예시 답, 무료)", value=not config.has_api_key())
        thread = st.text_input(
            "편지 묶음",
            placeholder=f"비우면 한 번짜리 편지 (예: {letter_thread.default_name(family.family_id, fake)})",
            help="같은 이름으로 만든 실행은 앞의 편지를 이어 받고(지시서 v5), 9단계가 이번 편지도 묶음에 쌓는다",
        ).strip()
        photo_mode = st.selectbox(
            "그 시절 사진 붙이기",
            PHOTO_MODES,
            index=PHOTO_MODES.index(config.PHOTO_MODE) if config.PHOTO_MODE in PHOTO_MODES else 0,
            format_func={"auto": "가끔 (몇 통에 한 번)", "always": "늘", "never": "붙이지 않음"}.get,
        )

    if not st.button("새 실행 만들기", type="primary", width="stretch"):
        return
    try:
        settings = data_shapes.Settings(reply_prompt=reply_prompt, effort=effort, fake=fake, photo=photo_mode)
        if letter is not None:
            run_dir = materials_loader.start_run(
                letter, child_age=child_age, settings=settings, photo=use_photo, source="studio", thread=thread
            )
        else:
            request = data_shapes.Request(
                family_id=family.family_id, child_age=child_age, source="studio", settings=settings, thread=thread
            )
            if source == "직접 쓰기":
                run_dir = run_folder.create(request, family, letter_text=text)
            elif upload is None:
                raise ValueError("편지 사진을 먼저 올린다")
            else:
                run_dir = run_folder.create(request, family, fax=(upload.name, upload.getvalue()))
    except (OSError, ValueError) as error:
        st.error(str(error))
        return
    st.session_state["run"] = run_dir.name
    st.rerun()


with st.sidebar:
    st.subheader("새 실행")
    new_run_form()

    st.divider()
    all_runs = run_folder.list_runs()
    if all_runs:
        names = [d.name for d in all_runs]
        current = st.session_state.get("run", names[0])
        st.session_state["run"] = st.selectbox("실행 기록", names, index=names.index(current) if current in names else 0)
    st.caption(f"모델: {config.GENERATE_MODEL} / 검증: {config.VERIFY_MODEL}")
    if not config.has_api_key():
        st.warning("API 키가 없다. inkback\\.env에 넣어야 AI 단계가 돈다. 그 전에는 가짜 모드로 흐름을 시험한다.")


if "run" not in st.session_state:
    st.title("단계 보기")
    st.info("왼쪽에서 편지를 고르고 '새 실행 만들기'를 누른다.")
    st.stop()

run_dir = run_folder.RUNS_DIR / st.session_state["run"]
try:
    log = run_folder.read(run_dir, "run.json")
except (FileNotFoundError, ValueError):
    log = None  # 예전 방식으로 만든 실행


# ---------------- 가운데: 보여 주기와 고치기 ----------------


def step_status(step) -> str:
    entry = log.steps.get(str(step.STEP)) if log else None
    if run_folder.output_of(step, run_dir):
        return "stand_in" if entry and entry.status == "done" and entry.stand_in else "done"
    if entry and entry.status != "done":
        return entry.status
    return "not_built" if is_stub(step) else "waiting"


def edit_file(path: Path, key: str, deletable: bool = True) -> None:
    """텍스트 파일을 보여 주고 고쳐 저장할 수 있게 한다. JSON은 schemas의 모양 검사를 거친다."""
    text = st.text_area(path.name, path.read_text(encoding="utf-8"), height=260, key=f"ta{key}{path.stat().st_mtime}")
    left, right = st.columns(2)
    if left.button("고친 내용 저장", key=f"save{key}", width="stretch"):
        try:
            run_folder.write(path.parent, path.name, text)
        except ValueError as error:
            st.error(str(error))
        else:
            st.toast(f"{path.name} 저장")
            st.rerun()
    if deletable and right.button("결과 지우기", key=f"del{key}", width="stretch"):
        path.unlink()
        st.rerun()


def show_result(step) -> None:
    """단계 결과 파일을 보여 준다. 없으면 예시로 채울 수 있다."""
    out = run_folder.output_of(step, run_dir)
    if out is None:
        if step.EXAMPLE is not None and st.button(
            "예시로 채우기", key=f"ex{step.STEP}", help="이 단계 대신 예시 결과를 넣어 다음 단계를 시험한다"
        ):
            run_folder.write(run_dir, step.OUTPUT, step.EXAMPLE)
            st.rerun()
        return
    if out.suffix in IMAGE_TYPES:
        st.image(str(out), width="stretch")
        if out.name == reply_jpg.FILENAME:  # 8단계 손글씨 렌더: 답장 그림과 팩스 파일 받기
            st.download_button(
                f"{out.name} 받기", out.read_bytes(), file_name=f"{run_dir.name}.jpg", mime="image/jpeg", key=f"dljpg{step.STEP}"
            )
            if (fax := run_dir / fax_tiff.FILENAME).is_file():
                st.download_button(
                    f"{fax.name} 받기 (팩스로 보낼 흑백 TIFF)",
                    fax.read_bytes(),
                    file_name=f"{run_dir.name}_{fax.name}",
                    mime="image/tiff",
                    key=f"dlfax{step.STEP}",
                )
    elif out.suffix in TEXT_TYPES:
        edit_file(out, f"step{step.STEP}")
        if step.STEP == step7_attach_photo.STEP and (picture := run_dir / step7_attach_photo.FILE).is_file():
            st.image(str(picture), caption=f"동봉할 사진 ({picture.name})", width=480)
    else:
        st.download_button(f"{out.name} 받기", out.read_bytes(), file_name=out.name, key=f"dl{step.STEP}")


def show_order() -> None:
    """주문서(request.json)와 들어온 편지를 보여 준다."""
    try:
        request = run_folder.read(run_dir, "request.json")
        family = run_folder.read(run_dir, "family.json")
    except (FileNotFoundError, ValueError) as error:
        st.warning(f"주문서를 읽지 못했다. 예전 방식의 실행이면 새로 만든다.\n\n{error}")
    else:
        st.markdown(f"**{family.child_name}({request.child_age}살)의 편지 → {family.parent_name}({family.relation})**")
        settings = request.settings
        st.caption(
            f"보낸 날 {request.sent_on}  |  지시서 {settings.reply_prompt}  |  "
            + ("가짜 모드" if settings.fake else f"생각 깊이 {settings.effort}")
            + f"  |  {request.source} {request.letter_id}"
            + "  |  "
            + (f"편지 묶음 {request.thread}" if request.thread else "한 번짜리 편지")
            + f"  |  사진 {settings.photo}"
        )
    typed = run_dir / "letter_in.txt"
    photo = run_folder.find(run_dir, "fax_in.*")
    if typed.exists():
        with st.container(border=True):
            st.text(typed.read_text(encoding="utf-8"))
    elif photo is not None and photo.suffix in IMAGE_TYPES:
        st.image(str(photo), caption=f"받은 편지 ({photo.name})", width="stretch")
    elif photo is not None:
        st.caption(f"받은 편지: {photo.name} (화면 미리보기 없음)")


def calls_note(calls) -> str:
    """단계가 부른 Claude: 토큰 수, 가짜 모드면 '가짜 답'."""
    if any(call.model == claude_api.FAKE_MODEL for call in calls):
        return ", 가짜 답"
    used = sum(call.input_tokens + call.output_tokens for call in calls)
    return f", 토큰 {used:,}" if used else ""


# ---------------- 가운데: 화면 ----------------
st.title(f"실행 {run_dir.name}")
top_l, top_r = st.columns([1, 2])
with top_l:
    show_order()
with top_r:
    st.markdown("**진행 상황**")
    for step in ALL_STEPS:
        st.markdown(f"{step.STEP}. {step.NAME}  {BADGE[step_status(step)]}")
    if log and (run_dir / "request.json").exists():
        st.caption(f"기록: {run_folder.summary(run_dir)} (단계마다 마지막 실행 기준)")
    st.caption(f"결과 파일 위치: {run_dir}")
    if st.button("이어서 끝까지 실행", type="primary", help="결과가 없는 단계부터 차례로 돌리고, 완료가 아닌 단계에서 멈춘다"):
        with st.spinner("단계를 차례로 돌리는 중..."):
            results = run_engine.run(run_dir)
        if results and results[-1][1].status != "done":
            stopped_step, stopped = results[-1]
            st.session_state[f"msg{stopped_step.STEP}"] = stopped
        st.rerun()

st.divider()

for step in ALL_STEPS:
    status = step_status(step)
    entry = log.steps.get(str(step.STEP)) if log else None
    with st.container(border=True):
        head_l, head_r = st.columns([4, 1])
        head_l.subheader(f"{step.STEP}. {step.NAME}  {BADGE[status]}")
        info = [step.DOES, f"도구: {step.TOOL}", f"{', '.join(step.INPUTS).replace('|', ' 또는 ')} → {step.OUTPUT}"]
        if is_stub(step):
            note = run_folder.stand_in_note(step)
            info.append(f"개발 {step.PHASE}단계에서 만든다" + (f". 그때까지 대역: {note}" if note else ""))
        if entry:
            info.append(f"마지막 실행 {entry.seconds}초" + calls_note(entry.calls))
        head_l.caption("  |  ".join(info))
        if head_r.button("이 단계 실행", key=f"run{step.STEP}", width="stretch"):
            st.session_state[f"msg{step.STEP}"] = run_folder.run_step(step, run_dir)
            st.rerun()

        msg = st.session_state.pop(f"msg{step.STEP}", None)
        if msg is not None:
            NOTICE[msg.status](msg.message if msg.status != "error" else "오류가 났다")
            if msg.status == "error":
                st.code(msg.message)
        show_result(step)

with st.expander("이 실행의 주문서와 가족 사본 고치기 (request.json, family.json)"):
    st.caption("이 실행에서만 바뀐다. Data_families(demo)/의 원본은 그대로다.")
    for name in ("request.json", "family.json"):
        if (run_dir / name).exists():
            edit_file(run_dir / name, name, deletable=False)
