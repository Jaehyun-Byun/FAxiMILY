"""API 서버가 표준 입력으로 받은 편지를 Inkback 엔진에 넣는 작은 진입점입니다."""

import json
import sys
from pathlib import Path

import config
import data_shapes
import materials_loader
import run_engine
import run_folder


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
    request = data_shapes.Request(
        family_id=family_id,
        child_age=child_age,
        source="fax",
        settings=data_shapes.Settings(fake=False if require_real_api else (not config.has_api_key())),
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
    failed = next((result for _, result in results if result.status != "done"), None)
    if failed is not None:
        raise RuntimeError(failed.message)

    reply = run_folder.read(run_dir, "reply.json")
    image_path = run_dir / "reply.jpg"
    output_fax_path = run_dir / "fax_out.tiff"
    if not image_path.is_file():
        raise RuntimeError("답장 이미지를 만들지 못했습니다.")
    if not output_fax_path.is_file():
        raise RuntimeError("팩스 전용 문서를 만들지 못했습니다.")
    print(
        json.dumps(
            {
                "run_id": run_dir.name,
                "content": reply.body,
                "image_file": image_path.name,
                "fax_file": output_fax_path.name,
                "fake": request.settings.fake,
            },
            ensure_ascii=True,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
