# (2026-11-29) @Jaehyun-Byun 실행 폴더 하나를 1단계부터 차례로 처리하는 엔진의 문입니다. simulate, studio, 서버가 모두 이 문으로 들어옵니다.

"""
엔진의 문

엔진은 실행 폴더만 본다. 폴더를 만드는 것은 부르는 쪽(simulate, studio, 서버)의 일이다.

코드 (simulate, studio)
  run_engine.run(run_dir)            결과가 없는 단계부터 끝까지
  run_engine.run(run_dir, until=4)   4단계 지시문까지만 (글 편지는 API 비용 없음, 사진 편지는 1단계에서 Claude가 읽는다)

터미널 (서버, 이어서 돌리기. inkback 폴더에서)
  python run_engine.py out/runs/<실행 이름>            이어서 돌린다 (결과가 있는 단계는 그대로 둔다)
  python run_engine.py out/runs/<실행 이름> --redo 5   5단계부터는 결과가 있어도 다시 만든다

서버는 새 실행 폴더에 request.json, family.json, fax_in.pdf를 넣은 뒤 이 파일을 명령으로 부른다.
모든 단계가 완료면 종료 코드 0, 중간에 멈추면 1을 돌려주고, 멈춘 까닭은 run.json에 남는다.
새 편지로 시험할 때는 simulate.py를 쓴다.
"""

import argparse
import sys
from pathlib import Path

import materials_loader
import run_folder
from steps import ALL_STEPS


def run(run_dir: Path, *, until: int | None = None, redo: int | None = None, report=None) -> list:
    """1단계부터 차례로 돌린다. 결과가 이미 있는 단계는 그대로 두고(redo 단계부터는 다시 만든다),
    완료가 아닌 단계가 나오거나 until 단계를 마치면 멈춘다. 돌린 단계와 결과의 목록을 돌려준다."""
    results = []
    for step in ALL_STEPS:
        if until is not None and step.STEP > until:
            break
        if (redo is None or step.STEP < redo) and run_folder.output_of(step, run_dir):
            continue
        result = run_folder.run_step(step, run_dir)
        results.append((step, result))
        if report:
            report(step, result)
        if result.status != "done":
            break
        if step.STEP == 1:
            _send_to_addressee(run_dir)
            _age_from_letter_date(run_dir)
    return results


def _send_to_addressee(run_dir: Path) -> None:
    """편지 첫머리에서 부른 부모("미정이에게", "Dear 순영")의 가족으로 실행을 보낸다 (2026-12-10).

    고른 가족과 같거나 아무도 부르지 않았으면 그대로 둔다. 부르는 쪽(서버, simulate, studio)이 고른 가족보다 편지가 앞선다.
    """
    letter = run_folder.read(run_dir, "letter.json")
    family_id = materials_loader.family_for_letter(letter.text)
    if family_id and family_id != run_folder.read(run_dir, "request.json").family_id:
        run_folder.retarget(run_dir, materials_loader.load_family(family_id))



def _age_from_letter_date(run_dir: Path) -> None:
    """편지 끝에 적은 날("2028년 3월 5일 서윤이가")로 자녀 나이를 다시 센다 (2026-12-10, 데모용).

    2028년이라 쓰면 지금보다 두 살 위, 2024년이라 쓰면 두 살 아래의 서윤이 되고, 같은 나이 규칙에 따라
    그 나이의 부모가 답한다. 나이는 편지 쓰는 서윤의 생일(config.WRITER_BIRTH_DATE)로 세므로 미정에게든 순영에게든 같다.
    날이 없으면 부르는 쪽이 준 나이 그대로.
    보낸 날(sent_on)도 편지 끝 날짜로 둔다 (2026-12-10 멀티턴 데모: 같은 날 연달아 돌려도 편지 날짜만큼 시간이 흘러
    부모의 답장 시점(as_of)이 그만큼 나아가고, 지난 편지 목록의 날짜도 편지에 적힌 날이 된다).
    """
    day = materials_loader.letter_date(run_folder.read(run_dir, "letter.json").text)
    if day is None:
        return
    age = materials_loader.writer_age_on(day)  # 가족 데이터 속 자녀 생일이 아니라 편지 쓰는 서윤의 생일로
    if not 1 <= age <= 130:
        return
    request = run_folder.read(run_dir, "request.json")
    run_folder.write(run_dir, "request.json", request.model_copy(update={"child_age": age, "written_on": day, "sent_on": day}))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="실행 폴더 하나를 1단계부터 차례로 처리한다")
    parser.add_argument("run_dir", type=Path, help="돌릴 실행 폴더 (out/runs/<실행 이름>)")
    parser.add_argument("--until", type=int, metavar="N", help="N단계까지만 돌린다")
    parser.add_argument("--redo", type=int, metavar="N", help="N단계부터는 결과가 있어도 다시 만든다")
    args = parser.parse_args(argv)
    if not args.run_dir.is_dir():
        parser.error(f"실행 폴더 {args.run_dir}이(가) 없다")

    print(f"실행 폴더: {args.run_dir}")
    results = run(args.run_dir, until=args.until, redo=args.redo, report=_print)
    stopped = any(result.status != "done" for _, result in results)
    print("여기서 멈췄다." if stopped else "끝났다.")
    return 1 if stopped else 0


def _print(step, result: run_folder.StepResult) -> None:
    tokens = sum(call["input_tokens"] + call["output_tokens"] for call in result.calls)
    took = f"({result.seconds}초" + (f", 토큰 {tokens:,}" if tokens else "") + ")"
    head = f"[{step.STEP}/{len(ALL_STEPS)}] {step.NAME}:"
    if result.status == "error":
        print(head, "오류가 났다", took)
        print(result.message)
    else:
        print(head, result.message, took)


if __name__ == "__main__":
    sys.exit(main())
