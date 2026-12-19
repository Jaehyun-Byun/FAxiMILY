# (2026-12-04) @Jaehyun-Byun 단계, 실행 폴더 파일, 재료가 서로 약속을 지키는지 확인하는 테스트입니다. 새 단계나 재료를 넣으면 여기가 먼저 알려 줍니다.

import re

import pytest

import reply_checks
import config
import letter_thread
import materials_loader
import run_engine
import run_folder
import data_shapes
from conftest import FAKE
from steps import ALL_STEPS, is_stub, step1_read_child_letter, step6_check_facts, step9_remember_letters

STEP_NAMES = ("STEP", "NAME", "DOES", "TOOL", "INPUTS", "OUTPUT", "PHASE", "EXAMPLE", "run")


def test_folders_exist():
    for folder in (config.PROMPTING_DIR, config.DEMO_FAMILIES_DIR, config.SAMPLE_LETTERS_DIR, config.OUT_DIR):
        assert folder.is_dir(), folder


def test_steps_keep_the_shape():
    assert [step.STEP for step in ALL_STEPS] == list(range(1, len(ALL_STEPS) + 1))
    for step in ALL_STEPS:
        missing = [name for name in STEP_NAMES if not hasattr(step, name)]
        assert not missing, f"{step.__name__}에 {missing}이(가) 없다"
        assert isinstance(step.INPUTS, tuple), f"{step.__name__}.INPUTS는 튜플이어야 한다"


def test_every_input_has_a_maker():
    """단계가 읽는 파일은 부르는 쪽이 넣은 파일이거나, 앞 단계가 만든 파일이어야 한다."""
    made = set(data_shapes.CALLER_FILES)
    for step in ALL_STEPS:
        for name in step.INPUTS:
            assert name in made, f"{step.STEP}단계가 읽는 {name}을(를) 만드는 곳이 없다"
        assert step.OUTPUT not in made, f"{step.OUTPUT}을(를) 두 곳에서 만든다"
        made.add(step.OUTPUT)


def test_examples_fit_their_file():
    """'예시로 채우기'의 예시도 그 파일의 모양에 맞아야 한다. JSON 결과는 모양이 schemas에 있어야 한다."""
    for step in ALL_STEPS:
        shape = data_shapes.RUN_FILES.get(step.OUTPUT)
        if step.OUTPUT.endswith(".json"):
            assert shape is not None, f"{step.OUTPUT}의 모양이 data_shapes.RUN_FILES에 없다"
        if step.EXAMPLE is None:
            continue
        if shape is None:
            assert isinstance(step.EXAMPLE, str), step.OUTPUT
        else:
            shape.model_validate(step.EXAMPLE)


def test_unbuilt_steps_are_known():
    """아직 비어 있는 단계 목록. 단계를 새로 만들면 여기서 뺀다 (studio의 '미구현' 표시도 이 판정을 쓴다)."""
    assert [step.STEP for step in ALL_STEPS if is_stub(step)] == []


def test_stand_ins_are_known():
    """대역이 있는 단계. 진짜 단계를 만들면 그 파일의 stand_in을 지우고 여기서 뺀다. 대역의 설명 첫 줄은 화면에 나온다.

    3단계는 진짜가 있지만 대역을 남긴다: 기억 DB(Docker)가 없는 컴퓨터와 테스트에서는 대역이 돈다.
    7단계(사진 부록)도 같다: 가짜 모드이거나 이미지 모델 키가 없으면 사진 대신 사진 자리를 그린다.
    """
    with_stand_in = [step for step in ALL_STEPS if hasattr(step, "stand_in")]
    assert [step.STEP for step in with_stand_in] == [3, 7]
    for step in with_stand_in:
        assert run_folder.stand_in_note(step), f"{step.__name__}.stand_in에 설명이 없다"


def test_families_load():
    family_ids = materials_loader.list_families()
    assert family_ids, "Data_families(demo)/에 가족이 하나도 없다"
    for family_id in family_ids:
        materials_loader.load_family(family_id)


def test_letters_load_and_point_to_a_family():
    family_ids = set(materials_loader.list_families())
    paths = materials_loader.list_letters()
    assert paths, "Sample_input_letters/에 시험 편지가 하나도 없다"
    letter_ids = []
    for path in paths:
        letter = materials_loader.load_letter(path)
        assert letter.family_id in family_ids, f"{path.name}의 가족 {letter.family_id}이(가) 없다"
        letter_ids.append(letter.letter_id)
    assert len(letter_ids) == len(set(letter_ids)), f"편지 id가 겹친다: {letter_ids}"


def test_photo_letters_reach_the_end(runs_dir):
    """사진이 있는 시험 편지는 사진으로 넣어도 가짜 모드로 끝까지 간다 (1단계가 사진을 실제로 열어 본다)."""
    letters = [materials_loader.load_letter(path) for path in materials_loader.list_letters()]
    with_photo = [letter for letter in letters if letter.photo is not None]
    assert with_photo, "Sample_input_letters/에 사진 편지가 없다"
    for letter in with_photo:
        run_dir = materials_loader.start_run(letter, settings=FAKE, photo=True)
        stopped = [(step.NAME, result.message) for step, result in run_engine.run(run_dir) if result.status != "done"]
        assert not stopped, (letter.letter_id, stopped)
        assert run_folder.read(run_dir, "letter.json").method == "ocr"


def test_prompting_parts_are_all_used():
    """prompting/의 부품(*_prompting.txt)은 모두 쓰인다: 답장 지시서가 부르거나({% include %}), 1단계, 6단계, 9단계가 읽는다.
    모든 지시문은 Jinja2 문법에 맞고, 지시서가 부르는 부품은 다 있다. 근거 설명({# #})은 Claude에게 가지 않는다."""
    rules = (step1_read_child_letter.READ_RULES_FILE, step6_check_facts.RULES_FILE, step9_remember_letters.RULES_FILE)
    used = set(rules)
    for name in materials_loader.reply_prompts():
        materials_loader.prompt_template(name)
        used |= set(re.findall(r'{% include "(.+?)" %}', (config.PROMPTING_DIR / name).read_text(encoding="utf-8")))
    assert used == {path.name for path in config.PROMPTING_DIR.glob("*_prompting.txt")}
    for name in rules:
        text = materials_loader.prompt_text(name)
        assert text.startswith("너는") and "{#" not in text and "#}" not in text, name


def test_prompts_are_listed():
    """지시서는 reply_v1~v4(비교용)와 reply_v5(기본)가 있고, 기본값(.env의 INKBACK_PROMPT, 없으면 v5)이 그중 하나다."""
    names = materials_loader.reply_prompts()
    assert {"reply_v1.txt", "reply_v2.txt", "reply_v3.txt", "reply_v4.txt", "reply_v5.txt"} <= set(names)
    assert config.PROMPT_TEMPLATE in names


@pytest.mark.parametrize("prompt", ["reply_v1.txt", "reply_v2.txt", "reply_v3.txt", "reply_v4.txt", "reply_v5.txt"])
def test_every_letter_reaches_the_end(runs_dir, prompt):
    """가짜 전체 흐름: 시험 편지마다 API 없이 9단계 끝까지 가고, 지시문에 빈칸이 없고, 자동 점검이 돈다 (지시서마다)."""
    settings = FAKE.model_copy(update={"reply_prompt": prompt})
    for path in materials_loader.list_letters():
        run_dir = materials_loader.start_run(materials_loader.load_letter(path), settings=settings)
        stopped = [(step.NAME, result.message) for step, result in run_engine.run(run_dir) if result.status != "done"]
        assert not stopped, (path.name, stopped)
        text = run_folder.read(run_dir, "prompt.txt")
        assert "{{" not in text and "{%" not in text and "\n\n\n" not in text, path.name
        assert reply_checks.check(run_dir), path.name


def test_letters_in_one_thread_build_on_each_other(runs_dir, threads_dir):
    """같은 묶음으로 세 통을 이어 보내면 (지시서 v5, 가짜 모드):
    첫 편지의 지시문에는 놀라는 블록이, 두 번째부터는 지난 편지 블록이 들어가고, 9단계가 묶음에 차례로 쌓는다.
    사진은 always로 둔 두 번째 답장에만 붙는다 (가짜 모드라 사진 자리)."""
    letter = materials_loader.load_letter(materials_loader.find_letter("s01"))
    for n, photo in enumerate(("never", "always", "never"), 1):
        settings = FAKE.model_copy(update={"reply_prompt": "reply_v5.txt", "photo": photo})
        run_dir = materials_loader.start_run(letter, settings=settings, thread=letter.family_id)
        stopped = [(step.NAME, result.message) for step, result in run_engine.run(run_dir) if result.status != "done"]
        assert not stopped, (n, stopped)
        prompt = run_folder.read(run_dir, "prompt.txt")
        assert ("[처음 받은 편지]" in prompt) == (n == 1), n
        assert ("[우리가 주고받은 편지]" in prompt) == (n > 1), n
        assert ("[동봉할 사진]" in prompt) == (photo == "always"), n
        assert "{{" not in prompt and "{%" not in prompt and "\n\n\n" not in prompt, n
        assert run_folder.read(run_dir, "photo.json").wanted == (photo == "always"), n
        assert (run_dir / "photo.jpg").is_file() == (photo == "always"), n
        assert run_folder.read(run_dir, "talk.json").exchange.n == n
    history = letter_thread.load(letter.family_id)
    assert [exchange.n for exchange in history.exchanges] == [1, 2, 3]
    assert history.family_id == letter.family_id
    assert history.exchanges[1].photo_caption and not history.exchanges[2].photo_caption
    assert (threads_dir / letter.family_id / letter_thread.FILE).is_file()
