"""API 서버가 표준 입력으로 받은 편지를 Inkback 엔진에 넣는 작은 진입점입니다."""

import json
import sys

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
    if not content:
        raise ValueError("편지 내용이 비어 있습니다.")

    family = materials_loader.load_family(family_id)
    request = data_shapes.Request(
        family_id=family_id,
        child_age=child_age,
        source="fax",
        settings=data_shapes.Settings(fake=not config.has_api_key()),
    )
    run_dir = run_folder.create(request, family, letter_text=content)
    results = run_engine.run(run_dir)
    failed = next((result for _, result in results if result.status != "done"), None)
    if failed is not None:
        raise RuntimeError(failed.message)

    reply = run_folder.read(run_dir, "reply.json")
    image_path = run_dir / "reply.jpg"
    fax_path = run_dir / "fax_out.tiff"
    if not image_path.is_file():
        raise RuntimeError("답장 이미지를 만들지 못했습니다.")
    if not fax_path.is_file():
        raise RuntimeError("팩스 전용 문서를 만들지 못했습니다.")
    print(
        json.dumps(
            {"run_id": run_dir.name, "content": reply.body, "image_file": image_path.name},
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
