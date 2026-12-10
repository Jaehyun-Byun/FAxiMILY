"""API 서버가 표준 입력으로 받은 편지를 Inkback 엔진에 넣는 작은 진입점입니다.

(2026-12-08 @Jaehyun-Byun) 같은 가족의 팩스는 하나의 편지 묶음(thread)으로 이어진다: 묶음 이름은 가족 id다
(가짜 모드면 "<가족>_가짜"). payload에 "thread"를 주면 그 이름을 쓰고, 빈 글자("")를 주면 쌓지 않는 한 번짜리 편지다.
"photo"(auto, always, never)를 주면 그 시절 사진을 붙일지 정한다 (없으면 .env의 INKBACK_PHOTO).
결과 JSON에는 thread, letter_no(묶음에서 몇 번째 편지인가), 사진을 붙였으면 photo_file(photo.jpg)이 더 붙는다.
"""

import json
import sys
from pathlib import Path

import config
import data_shapes
import letter_thread
import materials_loader
import run_engine
import run_folder
from steps import step9_remember_letters


def main() -> int:
    payload = json.load(sys.stdin)
    family_id = str(payload.get("family_id") or config.DEFAULT_FAMILY_ID)
    child_age = int(payload.get("child_age") or config.DEFAULT_CHILD_AGE)
    content = str(payload.get("content") or "").strip()
    input_fax_path = Path(str(payload.get("fax_path") or "")) if payload.get("fax_path") else None
    progress_file = Path(str(payload.get("progress_file"))) if payload.get("progress_file") else None
    require_real_api = bool(payload.get("require_real_api", False))
    if not content and input_fax_path is None:
        raise ValueError("편지 내용이나 수신 팩스 문서가 필요합니다.")
    if input_fax_path is not None and not input_fax_path.is_file():
        raise FileNotFoundError("수신 팩스 문서를 찾지 못했습니다.")
    if require_real_api and not config.has_api_key():
        raise RuntimeError("ANTHROPIC_API_KEY가 설정되지 않아 실제 답장을 생성할 수 없습니다.")

    def write_progress(data: dict[str, object]) -> None:
        if progress_file is None:
            return
        try:
            progress_file.parent.mkdir(parents=True, exist_ok=True)
            progress_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    family = materials_loader.load_family(family_id)
    fake = False if require_real_api else (not config.has_api_key())
    settings = {"fake": fake}
    if payload.get("photo"):
        settings["photo"] = str(payload["photo"])
    thread = str(payload.get("thread") or "") if "thread" in payload else letter_thread.default_name(family_id, fake)
    request = data_shapes.Request(
        family_id=family_id,
        child_age=child_age,
        source="fax",
        settings=data_shapes.Settings(**settings),
        thread=thread,
    )
    if input_fax_path is not None:
        run_dir = run_folder.create(request, family, fax=(input_fax_path.name, input_fax_path.read_bytes()))
    else:
        run_dir = run_folder.create(request, family, letter_text=content)

    write_progress({"run_id": run_dir.name, "current_step": 1, "last_done_step": 0})

    def on_step(step, result) -> None:
        write_progress(
            {
                "run_id": run_dir.name,
                "current_step": step.STEP + 1 if result.status == "done" else step.STEP,
                "last_done_step": step.STEP if result.status == "done" else step.STEP - 1,
                "last_status": result.status,
            }
        )

    results = run_engine.run(run_dir, report=on_step)
    failed = next(((step, result) for step, result in results if result.status != "done"), None)
    remembered = failed is None
    if failed is not None:
        failed_step, failed_result = failed
        if failed_step.STEP != step9_remember_letters.STEP:
            raise RuntimeError(failed_result.message)
        # 9단계 편지 기억만 실패했으면 답장은 다 만들어졌으니 보낸다. 묶음에 쌓지 못한 것만 알린다 (서버 기록용)
        why = (failed_result.message.strip().splitlines() or ["까닭이 적히지 않았다"])[-1]
        print(f"편지 기억(9단계)을 하지 못했다: {why}", file=sys.stderr)

    reply = run_folder.read(run_dir, "reply.json")
    image_path = run_dir / "reply.jpg"
    output_fax_path = run_dir / "fax_out.tiff"
    if not image_path.is_file():
        raise RuntimeError("답장 이미지를 만들지 못했습니다.")
    if not output_fax_path.is_file():
        raise RuntimeError("팩스 전용 문서를 만들지 못했습니다.")
    if remembered:
        talk = run_folder.read(run_dir, "talk.json")
        thread, letter_no = talk.thread, talk.exchange.n
    else:
        # 1단계가 편지의 받는 사람으로 가족을 바꿨을 수 있어 실행 폴더의 주문서를 다시 읽는다
        thread, letter_no = run_folder.read(run_dir, "request.json").thread, len(run_folder.read(run_dir, "history.json").exchanges) + 1
    result = {
        "run_id": run_dir.name,
        "content": reply.body,
        "image_file": image_path.name,
        "fax_file": output_fax_path.name,
        "fake": request.settings.fake,
        "thread": thread,  # 빈 글자면 쌓지 않는 한 번짜리 편지
        "letter_no": letter_no,  # 이 묶음에서 몇 번째 편지인가 (1이면 처음 받은 편지)
        "remembered": remembered,  # False면 답장은 나왔지만 편지 묶음에 쌓지 못했다
    }
    photo = run_folder.read(run_dir, "photo.json")
    if photo.wanted and photo.file and (run_dir / photo.file).is_file():
        result["photo_file"] = photo.file  # 답장 그림(reply.jpg)과 팩스 파일에는 이미 들어 있다. 따로 보여 주고 싶을 때만 쓴다
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
