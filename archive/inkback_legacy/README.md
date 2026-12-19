# inkback 레거시 (보관용)

2026-12-19에 `inkback/`에서 옮겨 온, 웹 대시보드가 쓰지 않는 예전 시험·개발 도구입니다. 더 이상 관리하지 않습니다.

| 항목 | 예전 역할 |
|---|---|
| `simulate.py` | 터미널에서 시험 편지로 답장 엔진 돌리기 |
| `studio_app.py`, `studio_tabs/` | 단계별 테스트 화면 (streamlit) |
| `Sample_input_letters/` | 시험 편지 |
| `tests/` | 엔진 단위 테스트 (pytest) |
| `scripts/` | 설치 점검(`check_setup.py`), 노래 자료 수집(`era_songs_from_wiki.py`) |

- 옮긴 시점에 `tests/`는 65개가 실패한 상태였습니다(이전 데모 가족과 만 나이 기준). 고치지 않고 그대로 옮겼습니다. 자세한 원인은 `docs/HANDOFF.md` 1-5절에 있습니다.
- 이 파일들은 `inkback/` 안에서 돌도록 만들어졌습니다. 다시 쓰려면 `inkback/`으로 되돌려야 합니다.
- `inkback/README.md`, `MEMORY_DB.md`, `prompting/README.md`에는 아직 이 도구들을 설명하는 부분이 남아 있습니다.
