# (2026-12-04) @Jaehyun-Byun 시뮬레이터(simulate.py)가 시험 편지와 직접 쓴 편지를 끝까지 돌려 편지 모양으로 보여 주고, 돈이 드는 실수는 시작 전에 막는지 확인하는 테스트입니다.

import re
from datetime import date

import pytest

import letter_thread
import materials_loader
import run_folder
import simulate

SIGNATURE = re.compile(r"\n\d{4}년 \d{1,2}월 \S+가\n")  # 편지 끝 줄: "1996년 11월 미정이가" (2026-12-10)


def test_one_letter_in_fake_mode(runs_dir, capsys):
    """가짜 전체 흐름: s01 편지가 API 없이 끝까지 가고, 편지(서명까지), 점검, 편지 기억, 기록, 저장 위치가 나온다.
    지시서 v5는 P.S.를 쓰지 않고, 묶음 없이 보낸 편지는 쌓지 않는다."""
    assert simulate.main(["s01", "--fake", "--prompt", "v5", "--attach", "never"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("━━ s01_")
    for head in ("\n1996년 11월 미정이가\n", "\n점검  ", "\n기억  한 번짜리 편지라 쌓지 않았다", "\n기록  ", "\n저장  ", "\n이미지  "):
        assert head in out, head
    assert "\nP.S. " not in out and "\n동봉  " not in out
    assert "가짜 모드" in out
    run_dir = run_folder.list_runs()[0]
    assert run_folder.read(run_dir, "request.json").source == "sim"
    assert (run_dir / "reply.md").exists()


def test_dry_shows_the_prompt(runs_dir, capsys):
    """--dry는 4단계 지시서까지만 만들고 지시서를 보여 준다 (글 편지는 API 없음, 키 없어도 된다)."""
    assert simulate.main(["s01", "s02", "--dry"]) == 0
    out = capsys.readouterr().out
    assert out.count("[페르소나]") == 2
    assert "점검" not in out


def test_photo_letter_read_only(runs_dir, capsys):
    """--photo --read: 사진 편지를 1단계까지만 읽고, 읽은 글과 정답 비교를 보여 준다 (가짜 모드)."""
    assert simulate.main(["s05", "--photo", "--read", "--fake"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("━━ s05_사진 [사진] → ")
    for head in ("\n읽은 글  fax_in.jpg", "\n  │ 엄마에게,", "\n읽기 어려운 곳  없음", "\n정답과 비교  글자 100% 같다", "\n기록  ", "\n저장  "):
        assert head in out, head
    assert "가짜 모드" in out
    run_dir = run_folder.list_runs()[0]
    assert (run_dir / "fax_in.jpg").exists()
    assert not (run_dir / "persona.json").exists()
    assert run_folder.read(run_dir, "letter.json").method == "ocr"


def test_photo_letter_to_the_end(runs_dir, capsys):
    """--photo만 주면 사진을 읽고 답장까지 간다. 사진을 얼마나 잘 읽었는지 한 줄이 붙는다."""
    assert simulate.main(["s05", "--photo", "--fake"]) == 0
    out = capsys.readouterr().out
    assert SIGNATURE.search(out) and "\n사진  읽기 어려운 곳 없음, 정답과 글자 100% 같다" in out


def test_thread_continues_and_attaches_a_photo(runs_dir, capsys):
    """--thread로 이어 보내면 9단계가 묶음에 차례로 쌓고, 두 번째 편지의 지시문은 앞의 편지를 기억한다.
    --attach always면 답장에 그 시절 사진(가짜 모드라 사진 자리)을 붙이고 '동봉' 줄이 나온다."""
    first = ["엄마, 나 이사했어.", "--family", "p99", "--thread", "p99", "--fake", "--prompt", "v5"]
    assert simulate.main([*first, "--attach", "always"]) == 0
    out = capsys.readouterr().out
    assert "\n동봉  사진 한 장 (" in out and "\n기억  묶음 p99의 1번째 편지로 쌓았다" in out

    assert simulate.main(["엄마, 이사한 집 좋아.", *first[1:], "--attach", "never"]) == 0
    out = capsys.readouterr().out
    assert "\n기억  묶음 p99의 2번째 편지로 쌓았다" in out and "\n동봉  " not in out
    newest = run_folder.list_runs()[0]
    assert "[우리가 주고받은 편지]" in run_folder.read(newest, "prompt.txt")
    assert len(letter_thread.load("p99").exchanges) == 2


def test_thread_of_another_family_stops_before_any_run(runs_dir, capsys):
    """한 묶음에는 한 가족의 편지만 쌓인다. 다른 가족의 묶음 이름을 주면 실행 폴더를 만들기 전에 멈춘다."""
    assert simulate.main(["미정아, 안녕.", "--family", "p01", "--thread", "함께", "--fake", "--attach", "never"]) == 0
    capsys.readouterr()
    before = run_folder.list_runs()
    with pytest.raises(SystemExit):
        simulate.main(["엄마, 안녕.", "--family", "p99", "--thread", "함께", "--fake"])
    assert "가족 p01의 편지 묶음이다" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        simulate.main(["s02", "s08", "--thread", "함께", "--fake"])  # 두 가족(p02, p01)의 편지를 한 묶음에
    assert "한 가족의 편지만" in capsys.readouterr().err
    assert run_folder.list_runs() == before


def test_reading_is_compared_with_the_answer():
    score, diffs = simulate.compare_reading("엄마, 나 요즘\n감이 안 와", "엄마, 나 요즘 잠이 안 와.")
    assert score == 85
    assert diffs == ['정답 "잠" → 읽은 글 "감"', '정답 "." → 읽은 글 (빠짐)']


def test_typed_letter(runs_dir, capsys):
    family_id = materials_loader.list_families()[0]
    assert simulate.main(["엄마,", "나", "이사했어.", "--family", family_id, "--age", "30", "--fake"]) == 0
    run_dir = run_folder.list_runs()[0]
    assert run_folder.read(run_dir, "letter_in.txt") == "엄마, 나 이사했어.\n"
    assert run_folder.read(run_dir, "request.json").child_age == 30


@pytest.mark.parametrize(
    "argv, message",
    [
        (["s01"], "API 키가 없다"),  # 진짜 모드인데 키가 없으면 실행 폴더를 만들기 전에 멈춘다
        (["s99", "--fake"], "시험 편지 s99"),
        (["s01", "--fake", "--prompt", "v99"], "reply_v99.txt"),
        (["s05", "--photo", "--dry"], "사진 편지는 1단계에서 Claude가 읽으므로"),  # 사진은 --dry여도 Claude를 부른다
        (["s01", "--photo", "--fake"], "s01_취업에는 사진이 없다"),
        (["엄마", "--family", "p99", "--photo", "--fake"], "--photo는 시험 편지에만"),
        (["엄마", "--family", "p99", "--thread", "../밖", "--fake"], "묶음 이름 '../밖'에는 한글, 영문, 숫자, _, -만 쓴다"),
    ],
)
def test_mistakes_stop_before_any_run(runs_dir, capsys, argv, message):
    with pytest.raises(SystemExit):
        simulate.main(argv)
    assert message in capsys.readouterr().err
    assert run_folder.list_runs() == []


def test_letter_goes_to_the_parent_it_names(runs_dir, threads_dir):
    """(2026-12-10) 편지 첫머리에서 부른 부모에게 간다: p01를 골라도 "순영이에게"면 이순영(p02)이 답하고,
    묶음도 부모마다 따로 쌓인다 (p02_가짜와 p01_가짜는 섞이지 않는다)."""
    letter = "순영이에게,\n나 요즘 회사 일이 힘들어."
    assert simulate.main([letter, "--family", "p01", "--thread", "p01_가짜", "--fake", "--attach", "never"]) == 0
    run_dir = run_folder.list_runs()[0]
    request = run_folder.read(run_dir, "request.json")
    assert (request.family_id, request.thread) == ("p02", "p02_가짜")
    assert run_folder.read(run_dir, "family.json").parent_name == "이순영"
    assert len(letter_thread.load("p02_가짜").exchanges) == 1 and not letter_thread.load("p01_가짜").exchanges


def test_letter_date_sets_the_age(runs_dir):
    """(2026-12-10) 편지 끝 날짜로 자녀 나이를 센다: 머리말이나 --age와 달라도, 2028년 3월 20일이면 서윤 27살이고
    같은 나이 규칙으로 서윤이를 낳고 엿새째의 김미정(2001년 3월 12일)이 답한다. 보낸 날도 편지 끝 날짜다."""
    letter = "미정이에게\n나 요즘 아기 생각을 해.\n2028년 3월 20일 서윤이가"
    assert simulate.main([letter, "--family", "p02", "--age", "25", "--dry"]) == 0
    run_dir = run_folder.list_runs()[0]
    request = run_folder.read(run_dir, "request.json")
    assert (request.family_id, request.child_age, request.written_on) == ("p01", 27, date(2028, 3, 20))
    persona = run_folder.read(run_dir, "persona.json")
    assert (persona.parent_age, persona.as_of) == (27, date(2001, 3, 12))
    assert request.sent_on == date(2028, 3, 20)


def test_same_day_is_the_same_age_for_both_parents(runs_dir):
    """(2026-12-10) 편지를 쓰는 서윤은 한 사람이다: 같은 날짜면 미정에게든 순영에게든 같은 나이(25살)로 세고,
    같은 나이의 부모가 답한다. 순영 쪽 데이터 속 자녀 생일(1997년)로 세지 않는다."""
    for letter, family_id, as_of in (
        ("미정이에게\n안녕.\n2026년 12월 10일 서윤이가", "p01", date(1999, 12, 20)),
        ("순영이에게\n안녕.\n2026년 12월 10일 서윤이가", "p02", date(1996, 10, 20)),
    ):
        assert simulate.main([letter, "--family", "p01", "--dry"]) == 0
        run_dir = run_folder.list_runs()[0]
        request = run_folder.read(run_dir, "request.json")
        persona = run_folder.read(run_dir, "persona.json")
        assert (request.family_id, request.child_age, persona.parent_age, persona.as_of) == (family_id, 25, 25, as_of)


def test_thread_time_follows_letter_dates(runs_dir):
    """(2026-12-10) 같은 날 연달아 돌려도 편지 끝 날짜만큼 시간이 흐른다: 12월 10일과 12월 17일 편지면
    1999년 12월 20일에 답한 미정이 두 번째는 일주일 뒤(12월 27일)에 답한다."""
    first = "미정이에게\n나 처음 편지 써 봐.\n2026년 12월 10일 서윤이가"
    second = "미정이에게\n답장 고마워, 또 써 봐.\n2026년 12월 17일 서윤이가"
    assert simulate.main([first, "--family", "p01", "--thread", "p01_가짜", "--fake"]) == 0
    assert simulate.main([second, "--family", "p01", "--thread", "p01_가짜", "--fake"]) == 0
    persona = run_folder.read(run_folder.list_runs()[0], "persona.json")
    assert persona.as_of == date(1999, 12, 27)
