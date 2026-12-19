# (2026-12-04) @Jaehyun-Byun 사람이 쓰는 재료(가족 폴더, 시험 편지 파일)를 바르게 읽고, 틀리면 고칠 곳을 알려 주는지 확인하는 테스트입니다.

import json
from datetime import date

import jinja2
import pytest

import config
import materials_loader
import run_folder
from conftest import SETTINGS, make_family


def write_family(base, folder="t01_김영희", **profile_changes):
    """가족 폴더 하나를 세 파일(profile, voice, memories)로 만든다."""
    path = base / folder
    path.mkdir(parents=True)
    profile = {
        "parent_name": "김영희",
        "relation": "엄마",
        "parent_birth_date": "1970-05-01",
        "child_name": "민지",
        **profile_changes,
    }
    files = {
        "profile.json": profile,
        "voice.json": {"address": "민지야"},
        "memories.json": [{"id": "m_001", "age": 25, "event": "첫 출근"}],
    }
    for name, data in files.items():
        (path / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def write_letter(base, name="s01_취업.txt", header="family: t01\nage: 25", body="엄마, 나 요즘 잠이 안 와."):
    base.mkdir(parents=True, exist_ok=True)
    path = base / name
    path.write_text(f"# 설명 줄\n{header}\n---\n{body}\n", encoding="utf-8")
    return path


@pytest.fixture
def folders(tmp_path, monkeypatch):
    """재료를 Data_families(demo)/, Sample_input_letters/ 대신 임시 폴더에서 읽게 한다."""
    families, letters = tmp_path / "families", tmp_path / "letters"
    families.mkdir()
    monkeypatch.setattr(materials_loader, "FAMILY_DIRS", (families,))
    monkeypatch.setattr(config, "SAMPLE_LETTERS_DIR", letters)
    return families, letters


def test_family_folder_becomes_one_family(folders):
    families, _ = folders
    write_family(families)
    assert materials_loader.list_families() == ["t01"]
    family = materials_loader.load_family("t01")
    assert family.family_id == "t01"  # 폴더 이름 "t01_김영희"에서 "_" 앞
    assert family.parent_birth_date == date(1970, 5, 1)
    assert family.voice.address == "민지야"
    assert family.memories[0].event == "첫 출근"


def test_family_typo_is_explained(folders):
    families, _ = folders
    write_family(families, parent_nmae="오타")
    with pytest.raises(ValueError, match="parent_nmae: 모르는 칸"):
        materials_loader.load_family("t01")


def test_same_family_id_twice_is_an_error(folders):
    families, _ = folders
    write_family(families, "t01_김영희")
    write_family(families, "t01_박영희")
    with pytest.raises(ValueError, match="두 폴더"):
        materials_loader.list_families()


def test_child_age_on_a_day():
    family = make_family(child_birth_date="2001-03-08")
    assert family.child_age_on(date(2026, 3, 7)) == 24
    assert family.child_age_on(date(2026, 3, 8)) == 25


def test_letter_header_and_body(folders):
    _, letters = folders
    letter = materials_loader.load_letter(write_letter(letters, header="family: t01\nage: 25\navoid: 휴대폰, 카톡"))
    assert (letter.letter_id, letter.title, letter.family_id, letter.child_age) == ("s01", "취업", "t01", 25)
    assert letter.avoid == ["휴대폰", "카톡"]
    assert letter.text == "엄마, 나 요즘 잠이 안 와."
    assert letter.photo is None


def test_letter_header_typo_is_explained(folders):
    _, letters = folders
    with pytest.raises(ValueError, match="머리말 줄"):
        materials_loader.load_letter(write_letter(letters, header="family: t01\nag: 25"))


def test_letter_with_photo(folders):
    _, letters = folders
    path = write_letter(letters, "s05_사진.txt")
    (letters / "s05_사진.jpg").write_bytes(b"fake")
    assert materials_loader.load_letter(path).photo == letters / "s05_사진.jpg"


def test_find_letter_by_id(folders):
    _, letters = folders
    path = write_letter(letters)
    assert materials_loader.find_letter("s01") == path
    with pytest.raises(FileNotFoundError, match="있는 편지: s01_취업"):
        materials_loader.find_letter("s99")


def test_find_letter_by_photo_path(folders):
    """사진 경로를 주면 같은 이름의 머리말 파일을 찾고, 없으면 만들라고 알린다."""
    _, letters = folders
    path = write_letter(letters, "s05_사진.txt")
    (photo := letters / "s05_사진.jpg").write_bytes(b"fake")
    assert materials_loader.find_letter(str(photo)) == path
    (lonely := letters / "s06_혼자.jpg").write_bytes(b"fake")
    with pytest.raises(FileNotFoundError, match="머리말 파일 s06_혼자.txt"):
        materials_loader.find_letter(str(lonely))


def test_start_run_from_letter(folders, runs_dir):
    families, letters = folders
    write_family(families)
    letter = materials_loader.load_letter(write_letter(letters))
    run_dir = materials_loader.start_run(letter, child_age=30, settings=SETTINGS)
    request = run_folder.read(run_dir, "request.json")
    assert (request.family_id, request.child_age, request.letter_id, request.source) == ("t01", 30, "s01", "sim")
    assert run_folder.read(run_dir, "letter_in.txt").strip() == "엄마, 나 요즘 잠이 안 와."
    assert run_folder.read(run_dir, "family.json").parent_name == "김영희"


def test_start_run_with_photo(folders, runs_dir):
    families, letters = folders
    write_family(families)
    path = write_letter(letters, "s05_사진.txt")
    (letters / "s05_사진.jpg").write_bytes(b"fake")
    run_dir = materials_loader.start_run(materials_loader.load_letter(path), photo=True, settings=SETTINGS)
    assert run_folder.find(run_dir, "fax_in.*").name == "fax_in.jpg"
    assert not (run_dir / "letter_in.txt").exists()


# ---------------- 지시문 (prompting/) ----------------


def test_prompt_comments_never_reach_claude(tmp_path, monkeypatch):
    """{# #} 설명 줄은 줄째 사라지고, 부품({% include %})은 그 자리에 그대로 들어간다."""
    monkeypatch.setattr(config, "PROMPTING_DIR", tmp_path)
    (tmp_path / "reply_v9.txt").write_text('{# 사람용 설명 #}\n[가]\n{% include "part_prompting.txt" %}\n[다]\n', encoding="utf-8")
    (tmp_path / "part_prompting.txt").write_text("{# 부품 설명 #}\n[나] {{ child }}\n\n", encoding="utf-8")
    assert materials_loader.prompt_template("reply_v9.txt").render(child="민지") == "[가]\n[나] 민지\n\n[다]\n"
    assert materials_loader.reply_prompts() == ["reply_v9.txt"]


def test_missing_prompt_or_part_is_named(tmp_path, monkeypatch):
    """없는 지시서는 있는 지시서를 알려 주고, 지시서가 부르는 부품이 없으면 그 파일 이름을 알려 준다."""
    monkeypatch.setattr(config, "PROMPTING_DIR", tmp_path)
    (tmp_path / "reply_v9.txt").write_text('{% include "typo_prompting.txt" %}\n', encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="부품 prompting/typo_prompting.txt"):
        materials_loader.prompt_template("reply_v9.txt")
    with pytest.raises(FileNotFoundError, match="있는 지시서: reply_v9.txt"):
        materials_loader.prompt_template("reply_v8.txt")


def test_prompt_text_without_blanks(tmp_path, monkeypatch):
    """채울 자리가 없는 지시문은 앞뒤 빈 줄 없이 글자로. 채울 자리를 쓰면 빈칸으로 넘어가지 않고 멈춘다."""
    monkeypatch.setattr(config, "PROMPTING_DIR", tmp_path)
    (tmp_path / "rules_prompting.txt").write_text("{# 설명 #}\n규칙 하나\n\n", encoding="utf-8")
    assert materials_loader.prompt_text("rules_prompting.txt") == "규칙 하나"
    (tmp_path / "blank_prompting.txt").write_text("{{ child }}에게\n", encoding="utf-8")
    with pytest.raises(jinja2.UndefinedError):
        materials_loader.prompt_text("blank_prompting.txt")


def test_era_speech_loads_sorted_and_rejects_repeats(tmp_path, monkeypatch):
    """또래 말(era_speech.json)은 날짜 순으로 읽고, 같은 말이 두 번 있으면 알려 준다. 파일이 없으면 빈 목록."""
    monkeypatch.setattr(config, "ERA_DIR", tmp_path)
    assert materials_loader.load_era_speech() == []
    item = {"text": "방가방가", "means": "반갑다", "kind": "PC통신 말", "since": "1995-12-30", "source": "신문"}
    later = {**item, "text": "왕따", "since": "1997-12-30"}
    (tmp_path / "era_speech.json").write_text(json.dumps([later, item], ensure_ascii=False), encoding="utf-8")
    assert [one.text for one in materials_loader.load_era_speech()] == ["방가방가", "왕따"]
    (tmp_path / "era_speech.json").write_text(json.dumps([item, item], ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="또래 말이 겹친다: 방가방가"):
        materials_loader.load_era_speech()


@pytest.mark.parametrize(
    "text, family_id",
    [
        ("미정이에게,\n잘 지내?", "p01"),
        ("Dear 순영,\n안녕", "p02"),
        ("순영아, 나야.", "p02"),
        ("To. 김미정\n안녕", "p01"),
        ("안녕\n나는 서윤이야\n미정에게 처음 편지를 써", "p01"),  # 빈 줄을 뺀 앞 세 줄 안이면 된다
        ("엄마, 나 요즘 잠이 안 와.", None),  # 아무도 부르지 않으면 부르는 쪽이 고른 가족 그대로
        ("미정이에게 그리고 순영아", None),  # 두 부모를 다 부르면 고르지 않는다
        ("안녕\n잘 지내\n요즘 바빠\n미정이에게 물어봤는데", None),  # 넷째 줄은 첫머리가 아니다
    ],
)
def test_family_for_letter_reads_the_addressee(text, family_id):
    """(2026-12-10) 편지 첫머리에서 부른 부모("미정이에게", "Dear 순영")의 가족을 찾는다."""
    assert materials_loader.family_for_letter(text) == family_id


@pytest.mark.parametrize(
    "text, day",
    [
        ("미정이에게\n안녕\n2028년 3월 5일 서윤이가", date(2028, 3, 5)),
        ("순영이에게\n안녕\n2024. 11. 2.\n서윤", date(2024, 11, 2)),
        ("미정이에게\n2025년 1월 1일에 이사했어\n잘 지내\n다음에 또 쓸게\n서윤", None),  # 끝 세 줄 밖의 날짜는 편지 날이 아니다
        ("미정이에게\n안녕\n2027년 2월 30일 서윤이가", None),  # 있을 수 없는 날
    ],
)
def test_letter_date_reads_the_sign_off(text, day):
    """(2026-12-10) 편지 끝에 적은 날("2028년 3월 5일 서윤이가")을 읽는다. 자녀 나이를 이 날로 센다."""
    assert materials_loader.letter_date(text) == day


def test_plain_letter_file_needs_no_header(tmp_path):
    """(2026-12-10) 머리말(---) 없이 편지 글만 있는 파일도 읽는다: 첫머리 "순영이에게"로 가족 p02,
    끝의 "2028년 11월 1일 서윤이가"로 서윤 27살. #으로 시작하는 줄도 편지 글로 둔다."""
    path = tmp_path / "s90_그냥편지.txt"
    path.write_text("순영이에게\n\n# 이것도 편지 글이야\n잘 지내?\n\n2028년 11월 1일 서윤이가\n", encoding="utf-8")
    letter = materials_loader.load_letter(path)
    assert (letter.family_id, letter.child_age, letter.avoid) == ("p02", 27, [])
    assert letter.text.startswith("순영이에게") and "# 이것도 편지 글이야" in letter.text
