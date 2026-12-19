# (2026-12-04) @Jaehyun-Byun 편지를 한 줄 명령으로 엔진에 넣고, 답장을 편지 모양과 자동 점검으로 보여 주는 시뮬레이터입니다. 실행: python simulate.py s01

"""
시뮬레이터: 한 줄로 돌리고 편지로 읽기 (inkback 폴더에서)

python simulate.py s01                 시험 편지 한 통 (Sample_input_letters/의 s01)
python simulate.py s01 s03             여러 통
python simulate.py all                 Sample_input_letters/ 전체
python simulate.py s01 --dry           4단계 지시서까지만 만들고 보여 준다 (글 편지는 무료, 바로)
python simulate.py s01 --fake          가짜 모드: Claude 대신 예시 답을 쓴다 (무료, 흐름 시험)
python simulate.py s05 --photo --read  손글씨 사진을 1단계에서 읽기만 하고, 읽은 글을 정답과 맞춰 본다 (Claude 1번)
python simulate.py s05 --photo         손글씨 사진으로 끝까지 (Claude 2번: 사진 읽기, 답장 쓰기)
python simulate.py "순영이에게, 잠이 안 와" --family p01 --age 25   직접 쓴 편지 (첫머리에서 부른 부모 p02이 답한다)
python simulate.py "미정아 또 썼어" --family p01 --thread p01 --fake   편지 묶음 p01로 이어 보낸다 (부모가 앞의 편지를 기억한다)
python simulate.py s01 --attach always --fake  답장에 그 시절 사진을 늘 붙인다 (auto: 몇 통에 한 번, never: 붙이지 않는다)

사진 편지: Sample_input_letters/에 머리말 파일(s11_내편지.txt)과 같은 이름의 사진(s11_내편지.jpg)을 둔다.
머리말 파일의 --- 아래에 사진 속 글을 쳐 두면, 그 글을 정답 삼아 읽은 글과 맞춰 본다 (비워 둬도 된다).

편지 묶음(--thread): 같은 이름으로 보낸 편지는 out/threads/<이름>/thread.json에 쌓이고(9단계 편지 기억), 다음 편지의
부모는 앞의 편지를 기억한다. 주지 않으면 쌓지 않는 한 번짜리 편지다. 한 묶음에는 한 가족의 편지만 넣는다.
묶음을 보고 지우기: python letter_thread.py list / show p01 / reset p01

더 고르기: --age 자녀 나이, --prompt 지시서 (v5 또는 reply_v5.txt, 예전 것과 비교하려면 v4, v3, v2, v1), --effort 생각 깊이
지시서와 지시문 부품은 prompting/에 있다 (prompting/README.md). 고친 뒤 --dry로 지시문만 만들어 보면 무료다.
답장 아래의 '점검'은 자동 점검(reply_checks.py), '검증'은 6단계 근거 검증이 고친 문장과 못 고친 것이다.
실행 폴더는 out/runs/에 남는다. studio의 '단계 보기'에서 같은 실행을 열어 단계마다 볼 수 있다.
"""

import argparse
import difflib
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from functools import partial
from pathlib import Path
from typing import get_args

import answer_moment
import claude_api
import reply_checks
import reply_jpg
import config
import letter_thread
import materials_loader
import run_engine
import run_folder
import data_shapes
from steps import ALL_STEPS, step8_render_handwriting
from steps import step2_decide_parent_age

SHOW_DIFFS = 10  # 정답과 다른 곳을 몇 곳까지 보여 줄까


@dataclass
class Job:
    """돌릴 편지 한 통."""

    label: str  # 화면에 보일 이름, 예: "s05_사진 [사진]"
    make: Callable[[], Path]  # 실행 폴더를 만드는 함수. 모든 확인이 끝난 뒤에 부른다
    photo: bool = False  # 사진 편지인가 (1단계에서 Claude가 읽는다)
    answer: str = ""  # 사진 속 글의 정답 (머리말 파일의 본문). 읽은 글과 맞춰 본다


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="편지를 엔진에 넣고 답장을 편지 모양으로 보여 준다")
    parser.add_argument("letters", nargs="+", metavar="편지", help="시험 편지 id(s01), all, 또는 --family와 함께 직접 쓴 편지")
    parser.add_argument("--family", metavar="ID", help="직접 쓴 편지를 받을 가족 (예: p01). 편지 첫머리가 다른 부모를 부르면 그 부모가 답한다")
    parser.add_argument("--known", type=int, default=0, metavar="N", help="이미 편지를 N번 주고받은 사이로 답한다 (묶음 기록 없이도, 2026-12-11)")
    parser.add_argument("--age", type=int, metavar="N", help="자녀 나이 (시험 편지의 나이 대신)")
    parser.add_argument("--photo", action="store_true", help="시험 편지의 본문 대신 같은 이름의 손글씨 사진을 넣는다 (1단계에서 Claude가 읽는다)")
    parser.add_argument("--read", action="store_true", help="1단계(편지 읽기)까지만: 읽은 글을 보여 주고 멈춘다")
    parser.add_argument("--dry", action="store_true", help="4단계 지시서까지만 만든다 (글 편지는 API 없음)")
    parser.add_argument("--fake", action="store_true", help="가짜 모드: Claude 대신 예시 답을 쓴다 (API 없음)")
    parser.add_argument("--prompt", metavar="지시서", help="답장 지시서 (예: v4, v3, reply_v1.txt)")
    parser.add_argument("--effort", choices=get_args(data_shapes.Effort), help="답장을 쓸 때 생각 깊이")
    parser.add_argument("--thread", metavar="이름", default="", help="편지 묶음 이름. 같은 묶음으로 이어 보내면 부모가 앞의 편지를 기억한다")
    parser.add_argument(
        "--attach", choices=("auto", "always", "never"), help="답장에 그 시절 사진을 붙일까 (기본은 .env의 INKBACK_PHOTO, 없으면 auto)"
    )
    args = parser.parse_args(argv)

    try:
        settings = _settings(args)
        jobs = _jobs(args, settings)
        _check_key(args, jobs)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # 터미널이 못 쓰는 글자가 답장에 있어도 멈추지 않게
    until = 1 if args.read else 4 if args.dry else None
    stopped = []
    for job in jobs:
        run_dir = job.make()
        print(_header(job.label, run_dir), flush=True)
        results = run_engine.run(run_dir, until=until)
        report, finished = _report(run_dir, results, until=until, answer=job.answer)
        print(report + "\n", flush=True)
        if not finished:
            stopped.append(job.label)

    if len(jobs) > 1:
        print(f"{len(jobs)}통 중 {len(jobs) - len(stopped)}통 끝" + (f", 멈춤: {', '.join(stopped)}" if stopped else ""))
    return 1 if stopped else 0


def compare_reading(read: str, answer: str) -> tuple[int, list[str]]:
    """사진에서 읽은 글을 정답과 글자 단위로 맞춰 본다. 띄어쓰기와 줄바꿈은 빼고 본다.

    (같은 정도 0~100, 다른 곳 목록)을 돌려준다. 다른 곳은 '정답 "잠" → 읽은 글 "감"'처럼 적는다.
    """
    want, got = "".join(answer.split()), "".join(read.split())
    matcher = difflib.SequenceMatcher(None, want, got, autojunk=False)
    diffs = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if i1 == i2:
            diffs.append(f'정답에 없는 "{got[j1:j2]}"')
        else:
            diffs.append(f'정답 "{want[i1:i2]}" → 읽은 글 ' + (f'"{got[j1:j2]}"' if j1 < j2 else "(빠짐)"))
    return int(matcher.ratio() * 100), diffs


def verify_lines(reply: data_shapes.Reply) -> list[str]:
    """6단계 근거 검증이 한 일: "검증  고친 문장 2 (지움 1), 경고 0"과 그 아래 한 줄씩."""
    removed = sum(1 for fix in reply.fixes if not fix.after)
    head = f"검증  고친 문장 {len(reply.fixes)}" + (f" (지움 {removed})" if removed else "") + f", 경고 {len(reply.warnings)}"
    lines = [head]
    for fix in reply.fixes:
        after = f'"{fix.after}"' if fix.after else "(지움)"
        lines.append(f'  - "{fix.before}" → {after}  [{fix.why}]')
    lines += [f"  ! {warning}" for warning in reply.warnings]
    return lines


def _settings(args) -> data_shapes.Settings:
    """명령줄의 --prompt, --effort, --fake, --attach를 실행 설정으로. 안 준 것은 .env의 기본값."""
    values = {"fake": args.fake}
    if args.attach:
        values["photo"] = args.attach
    if args.prompt:
        name = args.prompt if args.prompt.endswith(".txt") else f"reply_{args.prompt}.txt"
        if name not in materials_loader.reply_prompts():
            have = ", ".join(materials_loader.reply_prompts())
            raise ValueError(f"지시서 prompting/{name}이(가) 없다 (있는 지시서: {have})")
        values["reply_prompt"] = name
    if args.effort:
        values["effort"] = args.effort
    return data_shapes.Settings(**values)


def _jobs(args, settings: data_shapes.Settings) -> list[Job]:
    """돌릴 편지 목록. 틀린 id나 없는 사진은 실행 폴더를 하나도 만들기 전에 알린다."""
    if args.family:
        if args.photo:
            raise ValueError("--photo는 시험 편지에만 쓴다. 사진은 Sample_input_letters/에 머리말 파일(.txt)과 같은 이름으로 넣는다")
        family = materials_loader.load_family(args.family)
        age = args.age or materials_loader.writer_age_on(date.today())  # 편지 쓰는 서윤의 오늘 나이 (어느 부모든 같다)
        _check_thread(args.thread, family.family_id)
        request = data_shapes.Request(family_id=family.family_id, child_age=age, source="sim", settings=settings, thread=args.thread, known=args.known)
        return [Job("직접 쓴 편지", partial(run_folder.create, request, family, letter_text=" ".join(args.letters)))]

    every = args.letters == ["all"]
    paths = materials_loader.list_letters() if every else [materials_loader.find_letter(key) for key in args.letters]
    letters = [materials_loader.load_letter(path) for path in paths]
    families = sorted({letter.family_id for letter in letters})
    if args.thread and len(families) > 1:
        raise ValueError(f"한 묶음(--thread)에는 한 가족의 편지만 넣는다. 고른 편지의 가족: {', '.join(families)}")
    if families:
        _check_thread(args.thread, families[0])
    jobs = []
    for path, letter in zip(paths, letters):
        photo = args.photo or not letter.text  # 본문 없이 사진만 둔 편지는 늘 사진으로
        if photo and letter.photo is None:
            if every:
                continue  # all --photo: 사진이 있는 편지만 돌린다
            kinds = ", ".join(suffix.lstrip(".") for suffix in data_shapes.FAX_SUFFIXES)
            raise ValueError(
                f"{path.stem}에는 사진이 없다. Sample_input_letters/에 {path.stem}.jpg처럼 같은 이름으로 넣는다 "
                f"({kinds} 파일. 아이폰의 HEIC 사진은 JPG로 바꿔 넣는다)"
            )
        make = partial(
            materials_loader.start_run, letter, child_age=args.age, settings=settings, photo=photo, source="sim", thread=args.thread, known=args.known
        )
        label = f"{path.stem} [사진]" if photo else path.stem
        jobs.append(Job(label, make, photo=photo, answer=letter.text if photo else ""))
    if not jobs:
        raise ValueError("사진이 있는 시험 편지가 없다")
    return jobs


def _check_thread(thread: str, family_id: str) -> None:
    """이미 있는 묶음이 다른 가족의 것이면 실행 폴더를 만들기 전에 멈춘다 (한 묶음에는 한 가족의 편지만)."""
    if not thread:
        return
    owner = letter_thread.load(letter_thread.check_name(thread)).family_id
    if owner and owner != family_id:
        raise ValueError(f"묶음 {thread}은(는) 가족 {owner}의 편지 묶음이다. 가족 {family_id}의 편지는 다른 묶음 이름으로 보낸다")


def _check_key(args, jobs: list[Job]) -> None:
    """진짜 Claude를 부를 일이 있는데 API 키가 없으면, 실행 폴더를 만들기 전에 멈춘다."""
    if args.fake or config.has_api_key():
        return
    if any(job.photo for job in jobs):
        raise ValueError(
            "API 키가 없다. 사진 편지는 1단계에서 Claude가 읽으므로 키가 필요하다. "
            "--fake(가짜 모드)로 흐름만 보거나, inkback\\.env에 키를 넣는다"
        )
    if not (args.dry or args.read):
        raise ValueError("API 키가 없다. --fake(가짜 모드)나 --dry(지시서까지만)로 돌리거나, inkback\\.env에 키를 넣는다")


def _header(label: str, run_dir: Path) -> str:
    """━━ s01_취업 → p01 김미정 (1996년 11월 25일, 22살, 기억 모드) 4학년 가을, 음반회사 면접을 보고 결과를 기다리는 중
    ━━ s06_구조조정 → p02 이순영 (1997년 9월 9일, 26살, 기억 모드) 서윤이를 낳고 엿새째   ← 답장 시점(스냅샷)이 있으면
    """
    request = run_folder.read(run_dir, "request.json")
    family = run_folder.read(run_dir, "family.json")
    persona = step2_decide_parent_age.decide(family, request.child_age)
    who = f"{answer_moment.when(persona)}, {persona.parent_age}살, {persona.mode} 모드"
    return f"━━ {label} → {family.family_id} {family.parent_name} ({who})" + (f" {persona.moment}" if persona.moment else "")


def _report(run_dir: Path, results: list, *, until: int | None, answer: str = "") -> tuple[str, bool]:
    """답장(또는 읽은 글, 지시서, 멈춘 까닭), 점검, 기록, 저장 위치를 묶는다. 끝까지 갔는지도 돌려준다."""
    stopped = next(((step, result) for step, result in results if result.status != "done"), None)
    lines = []
    if stopped:
        step, result = stopped
        why = (result.message.strip().splitlines() or ["까닭이 적히지 않았다"])[-1]
        lines.append(f"멈춤  [{step.STEP}/{len(ALL_STEPS)}] {step.NAME}: {why}")
        if result.status == "error":
            lines.append(result.message.rstrip())
    elif until == 1:
        lines += _reading(run_dir, answer)
    elif until == 4:
        lines.append(run_folder.read(run_dir, "prompt.txt").rstrip())
    else:
        lines += [step8_render_handwriting.compose(run_dir), "", "점검  " + reply_checks.line(reply_checks.check(run_dir))]
        lines += verify_lines(run_folder.read(run_dir, "reply.json"))
        lines += _enclosed_and_remembered(run_dir)
    if not stopped and until != 1 and (note := _photo_note(run_dir, answer)):
        lines.append(note)
    record = _read_record(run_dir) if until == 1 else run_folder.summary(run_dir)
    lines += ["기록  " + record, f"저장  {run_dir}"]
    if not stopped and (jpg := run_dir / reply_jpg.FILENAME).is_file():
        lines.append(f"이미지  {jpg}")
    return "\n".join(lines), stopped is None


def _reading(run_dir: Path, answer: str) -> list[str]:
    """1단계 결과를 사람이 읽기 좋게: 읽은 글, 읽기 어려운 곳, 정답과 맞춰 본 결과."""
    letter = run_folder.read(run_dir, "letter.json")
    source = run_folder.find(run_dir, "letter_in.txt|fax_in.*")
    lines = [f"읽은 글  {source.name}을(를) 글자로 옮겨 letter.json에 남겼다"]
    lines += [f"  │ {line}".rstrip() for line in letter.text.splitlines()]
    if letter.method != "ocr":
        return lines
    lines.append(f"읽기 어려운 곳  {len(letter.unclear)}곳" if letter.unclear else "읽기 어려운 곳  없음")
    lines += [f"  - {spot}" for spot in letter.unclear]
    if not answer:
        lines.append("정답과 비교  건너뜀 (머리말 파일의 --- 아래에 사진 속 글을 쳐 두면 맞춰 본다)")
        return lines
    score, diffs = compare_reading(letter.text, answer)
    lines.append(f"정답과 비교  글자 {score}% 같다 (띄어쓰기, 줄바꿈은 빼고 비교)" + (f", 다른 곳 {len(diffs)}곳" if diffs else ""))
    lines += [f"  - {diff}" for diff in diffs[:SHOW_DIFFS]]
    if len(diffs) > SHOW_DIFFS:
        lines.append(f"  - 그 밖에 {len(diffs) - SHOW_DIFFS}곳")
    return lines


def _enclosed_and_remembered(run_dir: Path) -> list[str]:
    """7단계 사진 부록과 9단계 편지 기억이 한 일 한 줄씩.

    동봉  사진 한 장 ('97 12 24, 대역 (사진 자리)) 뒷면 "학교 앞 분식집에서"   <- 사진을 붙였으면
    기억  묶음 p01의 3번째 편지로 쌓았다. 대화 카드 4장, 닫은 카드 1장           <- 묶음이 있으면 (없으면 한 번짜리라 쌓지 않았다)
    """
    lines = []
    photo = run_folder.read(run_dir, "photo.json") if (run_dir / "photo.json").is_file() else None
    if photo is not None and photo.wanted:
        how = ", ".join(text for text in (photo.date_stamp, photo.made_by) if text)
        lines.append(f'동봉  사진 한 장 ({how}) 뒷면 "{photo.caption}"' + (f"  {run_dir / photo.file}" if photo.file else ""))
    talk = run_folder.read(run_dir, "talk.json") if (run_dir / "talk.json").is_file() else None
    if talk is not None:
        if talk.thread:
            closed = f", 닫은 카드 {len(talk.closed)}장" if talk.closed else ""
            lines.append(f"기억  묶음 {talk.thread}의 {talk.exchange.n}번째 편지로 쌓았다. 대화 카드 {len(talk.exchange.cards)}장{closed}")
        else:
            lines.append("기억  한 번짜리 편지라 쌓지 않았다 (--thread로 묶음 이름을 주면 이어진다)")
    return lines


def _photo_note(run_dir: Path, answer: str) -> str:
    """사진 편지를 끝까지(또는 지시서까지) 돌렸으면 한 줄: "사진  읽기 어려운 곳 없음, 정답과 글자 97% 같다"."""
    letter = run_folder.read(run_dir, "letter.json")
    if letter.method != "ocr":
        return ""
    parts = [f"읽기 어려운 곳 {len(letter.unclear)}곳" if letter.unclear else "읽기 어려운 곳 없음"]
    if answer:
        parts.append(f"정답과 글자 {compare_reading(letter.text, answer)[0]}% 같다")
    return "사진  " + ", ".join(parts)


def _read_record(run_dir: Path) -> str:
    """1단계만 돌렸을 때의 기록: "6.2초, 모델 claude-opus-5-5, 토큰 입력 4,812 + 출력 391"."""
    entry = run_folder.read(run_dir, "run.json").steps.get("1")
    if entry is None:
        return "기록 없음"
    parts = [f"{entry.seconds:.1f}초"]
    for call in entry.calls:
        if call.model == claude_api.FAKE_MODEL:
            parts.append("가짜 모드 (사진을 실제로 읽지 않고 예시 글을 돌려줬다)")
        else:
            parts.append(f"모델 {call.model}, 토큰 입력 {call.input_tokens:,} + 출력 {call.output_tokens:,}")
    if not entry.calls:
        parts.append("Claude를 부르지 않았다")
    return ", ".join(parts)


if __name__ == "__main__":
    sys.exit(main())
