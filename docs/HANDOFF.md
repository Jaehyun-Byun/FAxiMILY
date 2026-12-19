# HANDOFF

## 초기 프로젝트 이해

> 작성: 2026-12-19, 브랜치 `test/push-check` (기준 커밋 `0b4e441`).
> 이 섹션은 처음 한 번 쓰는 "초기 세팅"이다. 이후에는 바뀐 부분만 고친다.
> 근거는 직접 읽은 코드·데이터와 과정 PDF(`FAXIMILY — Process and final.pdf`, 63쪽, 저장소에는 올리지 않음)이다. 읽지 않은 내용은 "확인 안 함"으로 적었다.
> 비밀값 파일(`.env`, `solapi.env`)은 열지 않았다. 작업 시점에 저장소 안에 그런 파일은 없었다.

---

### 1. 개발 폴더 분석

#### 1-1. 폴더별 역할

| 폴더 | 역할 |
|---|---|
| `apps/web` | React + Vite 운영자용 웹(로컬). 라우트는 `src/App.tsx` |
| `services/api/app` | FastAPI 서버. 가족·기억·편지 보관, 팩스(Mock, SOLAPI) 송수신, 자동 회신 워커 |
| `services/api/tests` | API 자동 테스트 (pytest, 외부 호출은 목으로 대체) |
| `services/api/scripts` | SOLAPI 발신번호 점검(`validate_solapi_fax_sender.py`), 명시적 실발송(`send_solapi_test_fax.py`) |
| `inkback` | 답장 생성 엔진(9단계). 데이터, 지시문(prompting/), 편지지·글꼴 |
| `docs` | 운영 문서와 데모 부모 기록 정리본 |
| `archive/inkback_legacy` | 웹 대시보드가 쓰지 않는 예전 시험·개발 도구 (2026-12-19에 `inkback/`에서 옮김, 관리하지 않음): `simulate.py`, `studio_app.py`·`studio_tabs/`, `Sample_input_letters/`, `tests/`, `scripts/` |

**apps/web 페이지별 기능**

| 경로 | 파일 | 기능 · 호출 API |
|---|---|---|
| `/` | `DashboardPage.tsx` | 요약 상태 (`GET /dashboard/summary`) |
| `/data` | `DataRegistrationPage.tsx` | 가족 생년 정보 등록·초기화 (`/family/birth-information`), 텍스트 기억 등록 (`POST /memories`) |
| `/memories` | `MemoryReviewPage.tsx` | 텍스트 기억 조회·수정·삭제 (`/memories`) |
| `/letters` | `LetterGenerationPage.tsx` | 글 편지 또는 수신 팩스로 Inkback 답장 생성 (`POST /letters/inkback`, `/letters/inkback/from-fax`). 가족 `p01`, 나이 25로 고정해 보낸다 |
| `/fax/send` | `FaxSendPage.tsx` | SOLAPI 설정 확인, 생성된 답장 문서를 실제 팩스로 발송 (`/fax/solapi/status`, `/fax/generated-documents`, `/fax/send`) |
| `/archive` | `ArchivePage.tsx` | 생성된 답장 보관함 (`GET /letters`, `/letters/{id}`) |
| `/terminal` | `TerminalStatusPage.tsx` | 팩스 송수신 이벤트와 수신함 동기화 (`/fax/events`, `/fax/solapi/sync-inbox`) |
| `/dev` | `DeveloperPage.tsx` | 개발 모드 전용. 테스트 실행, 샘플 데이터, Mock 팩스, DB 초기화 (`/dev/*`, `/fax/mock/*`) |

별도로 API가 직접 내주는 모니터 화면이 있다: `GET /fax/auto-reply/monitor` (`services/api/app/fax_monitor.html`).

**services/api/app 모듈별 역할과 주요 엔드포인트**

| 모듈 | 역할 | 주요 엔드포인트 |
|---|---|---|
| `main.py` | 앱 진입점. 루트의 `.env`, `solapi.env`를 읽고 라우터를 등록. `FAX_AUTO_REPLY_ENABLED`면 시작 시 자동 회신 워커 시작. `FAXAI_DEV_MODE=1`이면 `dev` 라우터 추가 | `GET /health` |
| `dashboard.py` | 대시보드 요약 | `GET /dashboard/summary` |
| `family.py` | 가족 생년 정보 (SQLite `data/` 아래) | `GET/PUT/DELETE /family/birth-information` |
| `memory.py` | 텍스트 기억 CRUD (SQLite `data/memory.db`) | `GET/POST /memories`, `PUT/DELETE /memories/{id}` |
| `letter.py` | 답장 보관(SQLite `data/archive.db`)과 Inkback 호출 | `GET /letters`, `GET /letters/{id}`, `POST /letters`(임의 문장), `POST /letters/inkback`, `POST /letters/inkback/from-fax` |
| `fax.py` | 팩스 이벤트·자동 회신 기록 테이블, Mock 발송 | `POST /fax/mock/send`, `GET /fax/events` |
| `fax_macro.py` | Mock 수신 → 임의 답장 → Mock 회신 (초기 MVP 흐름) | `POST /fax/mock/incoming` |
| `solapi.py` | SOLAPI 클라이언트(인증 헤더, 번호 정규화, 발송) | - |
| `solapi_fax.py` | SOLAPI 수신함 조회, 웹훅 서명 검증, TIFF→PDF 변환(비율 보정), 실제 발송 | `GET /fax/solapi/status`, `POST /fax/solapi/sync-inbox`, `GET /fax/events/{id}/document`, `POST /fax/send`, `GET /fax/generated-documents`, `POST /fax/generated-documents/{run_id}/send`, `POST /fax/webhooks/solapi` |
| `fax_auto_reply.py` | 수신함 폴링 → Inkback → SOLAPI 회신 워커, 진행 상황 모니터 | `/fax/auto-reply/` 아래 `status`, `start`, `stop`, `poll-once`, `monitor-data`, `runs/{run_id}/preview.jpg·photo.jpg·reply.pdf`, `simulate-fax`, `reset-display`, `prepare-new`, `retry/{file_id}`, 그리고 `GET /fax/auto-reply/monitor` |
| `dev.py` | 개발 도구 | `POST /dev/tests/{suite}`, `POST /dev/sample-data`, `POST /dev/fax-status/{status}`, `DELETE /dev/databases` |

**services/api/tests**: `test_dashboard`, `test_dev`, `test_family`, `test_fax`, `test_fax_auto_reply`, `test_fax_macro`, `test_health`, `test_letter`, `test_memory`, `test_solapi` (10개 파일).

**inkback 데이터 구조**

`Data_era/` (모든 가족이 같이 쓰는 시대 자료, 4단계 지시문과 6단계 점검이 읽는다)

| 파일 | 항목 수 | 필드 |
|---|---|---|
| `era_events.json` | 119 | `id, occurred_on, date_precision, title, detail, kind, tags[], source, url` |
| `era_terms.json` | 60 | `term, aliases[], kind, since, since_precision, note` (그때 없던 말 점검용) |
| `era_speech.json` | 47 | `text, means, kind, since, since_note, who, how, source, url` (그 무렵 또래 말) |
| `era_culture.json` | 126 | `name, by, kind, since, since_precision, detail, importance, note, source, url` |
| `era_songs.json` | 543 | `name, by, kind, since, since_precision, detail, importance, source, url` |

`Data_families(demo)/<id>_<이름>/` (가족 하나 = 폴더 하나. `Data_families(real)/`도 모양은 같고 Git 제외)

| 파일 | 필드 |
|---|---|
| `profile.json` | `parent_name, relation, parent_birth_date, parent_birth_precision, death_age, child_name, child_relation, child_birth_date, child_birth_note, hometown, education, looks, traits[{text}], life[{age_from, age_to, place, doing}]` |
| `memories.json` | 기억 카드 배열: `id, age, occurred_on, date_precision, kind, event, detail, tags[], importance, source_date, source_text, era_events[]` |
| `people.json` | `id, name, relation, called, to_child, about` |
| `snapshots.json` | 나이별 답장 시점: `age, as_of, title, home, doing, people_now, child_stage, child_now, money, on_mind[], holding_on[], days, writing_scene, listening[], sources[]` |
| `voice.json` | 말투: `address, endings[], habit, notes, samples[], signature, phrases[{text}], style[], by_stage{...}, serious_about[]` |
| `hindsight.json` | `id, about_age_from, about_age_to, text, source_text` |
| `raw/index.json`, `raw/persona_source.md`, `raw/augmented.md` | 원문 보관과 목록 (`id, file, kind, title, collected_on, note`) |
| `looks.jpg` | p01, p02에만 있음 |

현재 데모 가족 (`profile.json` 기준):

| id | 부모 | 출생 | 자녀 | 기억 카드 수 |
|---|---|---|---|---|
| p01 | 최은정 (엄마) | 1968 | 재현 (아들, 1999-03-06) | 71 |
| p02 | 변정수 (아빠) | 1967 | 재현 (아들, 1999-03-06) | 108 |
| p03 | 김미정 (엄마) | 1974 | 서윤 (딸, 2001-03-06) | 116 |
| p04 | 오상훈 (아빠) | 1971 | 서윤 (딸, 2001-03-06) | 142 |

그 밖에 `prompting/`(지시서 `reply_v1~v5.txt`와 부품), `letter_papers/`, `fonts/`(가족별 글꼴은 `fonts/hands.json`)가 있다. 시험 편지와 시험 전용 가족(`p99_박선영`, `t09`)은 2026-12-19에 `archive/inkback_legacy/`로 옮겼다.

**docs/**: `new-device-setup.md`(새 기기 설치), `solapi.md`(SOLAPI 연동 운영 문서), `p01_최은정_기록정리.txt`, `p02_변정수_기록정리.txt`, `부모님_기록_전체정리.txt`(데모 부모 기록 정리본. 머리말만 확인했고 본문은 읽지 않음).

#### 1-2. 답장 생성 흐름 (코드 위치)

**API → 엔진 연결**

1. 진입점은 세 곳이다.
   - 웹에서 생성: `letter.py`의 `generate_and_archive_inkback_reply`(글 편지)와 `generate_and_archive_inkback_fax_reply`(수신 팩스). 이 둘이 `generate_inkback_reply` / `generate_inkback_fax_reply`를 부른다.
   - 자동 회신: `fax_auto_reply.py`의 `FaxAutoReplyWorker._run_loop` → `poll_once` → `_handle_item`. 수신 문서를 받고(`solapi_fax.download_received_fax_sync` / `ensure_received_fax_pdf`) `_call_run_inkback`을 부른다. 원본 TIFF가 있으면 TIFF를 넘긴다.
   - 시뮬레이션: `FaxAutoReplyWorker.start_simulated_fax` → `_run_simulated_fax`. 팩스기 없이 실제 엔진을 돌리고, SOLAPI 발송만 생략한다.
2. `letter.run_inkback`이 `inkback/api_generate.py`를 서브프로세스로 실행한다. 표준입력으로 JSON을 넘기고, 시간 제한은 300초, 취소 이벤트를 지원한다.
3. `api_generate.main`이 실행 폴더를 만들고(`run_folder.create`) `run_engine.run`을 부른 뒤, 결과 JSON(`run_id, content, image_file, fax_file, fake, thread, letter_no, remembered`)을 출력한다.
4. 자동 회신은 결과를 `letter.save_generated_reply`로 보관하고, `solapi_fax.get_generated_fax_document(run_id)`로 문서를 찾아 `SolapiClient.send_fax`로 회신한다. 상태는 `fax.update_auto_reply`에 기록한다. 가짜 모드 답장(`fake`)이면 발송을 막는다.

**엔진 9단계** (`inkback/run_engine.run`, 단계 목록은 `steps/__init__.py`의 `ALL_STEPS`. 각 단계는 `run(run_dir)`)

| 단계 | 파일 | 출력 |
|---|---|---|
| 1 편지 읽기 (사진이면 Claude로 전사, 180도 회전 재시도) | `steps/step1_read_child_letter.py` (`run`, `read_photo`) | `letter.json` |
| (1단계 직후) 첫머리 호칭으로 가족 선택, 편지 끝 날짜로 나이 결정 | `run_engine._send_to_addressee`(→ `materials_loader.family_for_letter`), `run_engine._age_from_letter_date`(→ `materials_loader.letter_date`) | `request.json` 갱신 |
| 2 Persona 판정 (부모 나이, 연도, 답장 시점 `as_of`) | `steps/step2_decide_parent_age.py` (`decide`, `continue_thread`) | `persona.json` |
| 3 기억 검색 (pgvector, 없으면 대역) | `steps/step3_search_memories.py` (`run`, `stand_in`, `talk_cards`) → `memory_store.py` | `memories.json` |
| 4 Prompt 조립 (기본 `reply_v5.txt`) | `steps/step4_build_prompt.py` (`run`, `photo_wanted`, `_closeness`) | `prompt.txt` |
| 5 답장 쓰기 (Claude) | `steps/step5_write_reply.py` (`run`) → `claude_api.py` | `draft.json` |
| 6 근거 검증 (코드 점검 + 가벼운 Claude, 해당 문장만 교체, 1회 재점검) | `steps/step6_check_facts.py` (`find_problems`, `apply`) → `answer_moment.py` | `reply.json` |
| 7 사진 부록 (Gemini, 키 없으면 대역) | `steps/step7_attach_photo.py` → `image_api.py`, `film_photo.py` | `photo.json`, `photo.jpg` |
| 8 손글씨 렌더 (편지지 + 글꼴, 팩스 TIFF) | `steps/step8_render_handwriting.py` → `letter_paper.py`, `paper_restyle.py`, `fax_tiff.py`, `reply_jpg.py` | `reply.jpg`, `reply.md`, `fax_out.tiff` |
| 9 편지 기억 (편지 묶음, 대화 카드) | `steps/step9_remember_letters.py` → `letter_thread.py` | `talk.json`, `out/threads/<묶음>/thread.json` |

자동 점검(분량, 호칭, P.S., 금지어 등)은 `reply_checks.py`가 맡는다(5단계에서 사용).

참고로 API의 `memory.py`(웹에서 입력하는 텍스트 기억, `data/memory.db`)는 엔진에 연결되어 있지 않다. 엔진은 `inkback/Data_families(...)` 폴더와 기억 DB(`memory_store.py`)만 읽는다. inkback 코드에서 `memory.db`를 참조하는 곳을 찾지 못했다.

#### 1-3. 실행 방법

README 기준(Windows PowerShell):

```powershell
npm.cmd install
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe -r services\api\requirements.txt
npm.cmd run dev:web                                                        # 웹 http://localhost:5173
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir services\api   # API http://127.0.0.1:8000/docs
```

- 엔진 단독 실행: `inkback/run_engine.py <실행 폴더>`, 또는 `api_generate.py`에 표준입력으로 JSON을 넣는다. simulate와 studio는 `archive/inkback_legacy/`로 옮겼다(`inkback/README.md`의 해당 설명은 고치지 않았다).
- 기억 DB: `inkback/docker-compose.yml`(PostgreSQL + pgvector). 꺼져 있거나 `INKBACK_MEMORY_DB`가 비어 있으면 3단계가 대역으로 돈다.
- `letter.run_inkback`은 API와 같은 Python(`sys.executable`)으로 `inkback/api_generate.py`를 실행한다. 그래서 `inkback/requirements.txt`도 같은 `.venv`에 설치해야 한다. 원래 README에는 이 줄이 빠져 있어서 2026-12-19에 추가했다. pillow 버전이 API 12.0.0, inkback 13.0.0으로 달라서 두 파일은 차례로 설치한다. API 테스트는 pillow 13.0.0에서도 49개 모두 통과했다.
- `inkback/image_api.py`(7단계 사진, 손글씨 다듬기)가 `httpx`를 쓰는데 `inkback/requirements.txt`에 없었다. 2026-12-19에 `httpx==0.28.1`을 추가했다.
- 작업한 PC에는 `.venv`와 `uv`가 없었다. 아래 테스트는 저장소 밖 임시 가상환경에서 돌렸다.

#### 1-4. 환경변수 (이름만)

- 루트 `.env` / `solapi.env` (`services/api/app/main.py`가 읽음, 예시는 `.env.example`): `SOLAPI_API_KEY`, `SOLAPI_API_SECRET`, `SOLAPI_FAX_NUMBER`, `SOLAPI_WEBHOOK_SECRET`, `FAX_AUTO_REPLY_ENABLED`, `FAX_AUTO_REPLY_POLL_SECONDS`, `FAX_AUTO_REPLY_RECIPIENT`, `FAX_AUTO_REPLY_FAMILY_ID`, `FAX_AUTO_REPLY_CHILD_AGE`, `FAX_AUTO_REPLY_INBOX_LIMIT`, `FAXAI_DEV_MODE`
- `inkback/.env` (`inkback/config.py`가 읽음, 예시는 `inkback/.env.example`): `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `MEMORY_DB_PASSWORD`, `INKBACK_MEMORY_DB`, `INKBACK_MEMORY_SCHEMA`, `INKBACK_EMBED_MODEL`, `INKBACK_GENERATE_MODEL`, `INKBACK_VERIFY_MODEL`, `INKBACK_REMEMBER_MODEL`, `INKBACK_GENERATE_EFFORT`, `INKBACK_VERIFY_EFFORT`, `INKBACK_PROMPT`, `INKBACK_DEFAULT_FAMILY`, `INKBACK_DEFAULT_CHILD_AGE`, `INKBACK_WRITER_BIRTH`, `INKBACK_WRITER_GENDER`, `INKBACK_PHOTO`, `INKBACK_PHOTO_EVERY`, `INKBACK_PHOTO_REFERENCE`, `INKBACK_IMAGE_MODEL`, `INKBACK_PAPER`, `INKBACK_PAPER_KEEP_DAYS`, `INKBACK_REPLY_COLOR`, `INKBACK_RESTYLE`, `INKBACK_RESTYLE_MIN_MATCH`, `INKBACK_HAND_FONT`, `INKBACK_JPG_FONT`

#### 1-5. 테스트 명령과 결과 (2026-12-19 실행)

```powershell
cd services\api; <python> -m pytest -q -p no:cacheprovider     # API
cd inkback;      <python> -m pytest -q -p no:cacheprovider     # 엔진
```

| 대상 | 결과 |
|---|---|
| `services/api/tests` | **49 passed** (경고 1개: starlette 내부 deprecation) |
| `inkback/tests` (지금은 `archive/inkback_legacy/tests`) | **65 failed, 291 passed, 8 skipped** (약 3분). 2026-12-19에 고치지 않고 레거시로 옮겼다 |

inkback 실패를 파일별로 세면 다음과 같다. `test_step4_build_prompt` 17, `test_memory_data` 11, `test_materials_loader` 8, `test_step7_attach_photo` 5, `test_simulate` 5, `test_step6_check_facts`·`test_step2_decide_parent_age`·`test_paper_choice` 각 3, `test_step8_render_handwriting`·`test_contract`·`test_answer_moment` 각 2, `test_step5_write_reply`·`test_step3_search_memories`·`test_reply_checks`·`test_letter_paper` 각 1.

- **Docker(기억 DB)가 꺼져 있어서 생긴 실패가 아니다.** `tests/conftest.py`가 일반 테스트에서는 DB 주소와 API 키를 지우고 대역으로 돌리고(74-75, 91행), DB가 필요한 테스트는 주소가 없으면 skip한다(99, 120행). 8 skipped가 이 경우로 보인다.
실패 원인 (2026-12-19, `--tb=short`로 실패 메시지를 확인해 분류):

| 원인 | 예시 | 성격 |
|---|---|---|
| A. 데모 가족 교체 (`f52de1e`): 테스트는 p01=김미정, p02=이순영(아들 지훈, 1997-09-09 스냅샷)을 전제로 하는데, 지금은 p01=최은정, p02=변정수, p03=김미정, p04=오상훈이고 이순영이 없다 | `test_materials_loader` "미정이에게"→p03, `test_memory_data` taeho·seongho 없음, `test_step4_build_prompt` "1997년 9월 9일을 사는 26살의 이순영", `test_contract` 묶음의 가족 불일치, `test_simulate` | 테스트가 낡음 |
| B. 한국 나이로 바꿈 (`f52de1e`, 코드 주석 "임시 데모 세팅"): `data_shapes.Family` 검증, `materials_loader.writer_age_on`, `step2.decide`가 연도-생년+1로 계산한다 | 시험용 가족 `t09`·`p99` 카드가 검증에서 거부됨("1990-01-08이면 20살인데 age가 19다"), 연도가 1년씩 당겨짐(1995→1994, 2030→2029), 스냅샷 나이 21~35 | 의도된 변경, 테스트와 시험 데이터는 만 나이 그대로 |
| C. `Request.known` 기본값 0→5 (`f52de1e`, "라포가 형성된 상태로 답장") | `test_v5_first_letter_is_a_surprise`: `[처음 받은 편지]` 대신 "6번째 편지" | 의도된 변경 |
| D. `letter_date`가 연·월만 있는 날짜도 읽게 바뀜 (`f52de1e`) | "2027년 2월 30일"(없는 날)을 None이 아니라 2027-02-15로 읽음 | 버그일 수 있음 |
| E. 새 데모 데이터의 내용 오류 | p01·p02에 원문(`source_text`)이 빈 카드, p02 `m_078`(1997-03-06)이 1999년생 자녀를 언급, p01 21살(1988-11-05) 스냅샷에 그때 없던 말 '수능', p02 25살(1991-10-15)에 그 뒤 노래 '보이지 않는 사랑' | 데이터를 고칠 문제 |
| F. 시험 편지 id 중복 | `Sample_input_letters/ue3_수첩첫장.txt`와 `ue3_첫출근.txt` | 데이터를 고칠 문제 |
| G. 기타 (원인을 끝까지 보지 않음) | `test_step5` 가짜 Claude 응답 부족(`IndexError`, `0b4e441`에서 `claude_api.py`가 바뀜), `test_letter_paper` 사진 위치 | 확인 필요 |

Docker(기억 DB)와는 관계가 없다. `inkback/README.md`와 `MEMORY_DB.md`의 설명도 아직 이전 데이터(김미정·이순영, 만 나이) 기준이다.

**처리 (2026-12-19)**: 웹 대시보드에서 쓰지 않는 시험용 도구라서 테스트와 데이터를 고치지 않고 `archive/inkback_legacy/`로 옮겼다. 위 E(데모 데이터 내용 오류)는 대시보드가 쓰는 `Data_families(demo)`에 그대로 남아 있다. D(`letter_date`의 없는 날짜 처리)는 지금 동작을 유지하기로 했다. 대시보드 경로는 옮긴 뒤 가짜 모드로 `api_generate.py`를 한 번 실행해 9단계가 끝까지 도는 것을 확인했다(`reply.jpg`, `fax_out.tiff` 생성). 지금 저장소에서 자동 테스트는 `services/api/tests`(49 passed)만 남았다.

#### 1-6. 아직 구현되지 않았거나 PDF와 다른 부분 (요약)

- 부모 기록 수집 앱(대화형 AI, PDF p.33-38)은 이 저장소에서 찾지 못했다. `apps/web`은 운영자용 웹이고, 텍스트 기억 입력(`/data`, `/memories`)은 엔진과 연결되지 않았다.
- 원자료 → LLM 기억 추출 → 기억 카드 파이프라인(PDF p.32 ①~⑤, p.42)은 코드로 없다. 데모 카드는 사람이 손으로 만든 JSON이다(`MEMORY_DB.md` "이번 데모는 사람이 손으로 했다고 가정").
- 엔진은 PDF의 7단계(p.32)가 아니라 9단계다. 사진 부록(7)과 편지 기억(9)이 늘었다. PDF의 "실패 시 재생성" 루프는 없다. 6단계가 문제 문장만 고치고 한 번 더 점검한 뒤, 남은 문제는 경고로만 둔다.
- 부모 고유 필체 재현(손글씨 샘플 → 폰트)은 없다. 가족마다 나눔손글씨 글꼴을 고정 지정한다(`fonts/hands.json`). PDF p.63도 이를 향후 과제로 둔다.
- 생성 설정: PDF 예시는 `temp: 0.7`인데, 코드는 temperature 대신 effort(`INKBACK_GENERATE_EFFORT`)를 쓴다(`config.py` 주석: 지금 모델은 temperature를 받지 않음).
- 호칭 판정: PDF p.44 예시 "엄마에게, 은정에게" 가운데 코드가 가족을 고르는 것은 이름 호칭뿐이다(`profile.json`의 `parent_name`). "엄마에게"는 기본 가족으로 간다.
- 자녀 나이 기준: `config.WRITER_BIRTH_DATE` 기본값이 `2001-03-06`(서윤)이다. 반면 p01·p02 데이터의 자녀는 재현(1999-03-06)이다. `INKBACK_WRITER_BIRTH`를 설정하지 않으면 날짜가 적힌 편지에서 나이가 서윤 기준으로 계산된다(실행으로 확인하지는 않음).

---

### 2. 과정 PDF 요약

출처: `FAXIMILY — Process and final.pdf` (Design Studio2, A_Team2, 63쪽). 텍스트 쪽은 추출해서, 이미지만 있는 쪽(p.2, 35, 36, 51, 52, 55)은 그림을 직접 보고 읽었다. p.60은 사진 4장 중 콘티 1장만 확인했다. p.56-57(라이브 데모)은 제목 말고 다른 텍스트가 없었고, 그림도 따로 확인하지 않았다.

**컨셉과 의도**
- "지금의 내 나이였던 부모님께 보내는 팩스". 오래된 팩스기와 부모의 기억을 업사이클한다(p.5).
- 흐름: 자녀가 고민을 손편지로 써서 FAxiMILY 번호로 팩스를 보낸다. AI가 같은 나이 시절 부모의 기억과 말투로 답장을 만든다. 답장은 필체를 반영한 종이 팩스로 돌아온다(p.5-6, p.22).
- 팩스를 고른 이유: 부모 세대의 통신 도구라는 맥락, 손글씨·사진을 아날로그 그대로 주고받을 수 있음, 연결음과 기다림이 주는 "과거와 통신하는" 감각, 손에 남는 출력물(p.19).
- 손글씨를 고른 이유: 손으로 쓰면 더 많이 털어놓는다는 연구, 필체가 보낸 사람의 정체성과 노력을 전한다는 연구(p.20). 다만 AI 답장의 효과는 검증되지 않았다고 PDF가 스스로 범위를 밝힌다.

**초기 아이디어에서 B안까지**
- 주제는 Product Afterlife, 쓰임을 다한 물건에서 새 쓰임을 찾는 것이었다(p.8). 후보는 장난감 AI 인형, 폐어구 부표 의자, 전기포트 세척 키트, 카세트·CD 감각 재생기 넷(p.9-10).
- 인형을 "기억을 물려주는 AI 인형"으로 발전시켰고, 대상·데이터 수집·AI와 실제 관계의 경계가 쟁점이 됐다(p.12-13).
- 방향 후보는 A 어린이의 비밀 친구, B 동갑이었던 부모를 만나는 성인 자녀, C 관계 문제의 매개였다. **B안**을 골랐다. 취업·독립·결혼 압박을 부모나 친구에게 털어놓기 어려운 성인 자녀가, 평가하지 않는 "그 나이의 부모"를 만나는 구도다(p.14-15).
- 근거로 든 연구: 공감 다음에 경험 공유가 올 때 지지적으로 느낀다, 비교가 심할수록 친구에게 도움 청하기를 피한다, 부모가 평가적으로 느껴지면 털어놓기를 줄인다, 부모의 청년기 이야기가 자녀의 전환기 해석에 쓰인다(p.16).
- 우려와 보완: AI가 기록에 없는 과거를 지어낼 수 있으니 기록에 있는 것만 말하고 추측은 "해석"이라고 밝힌다. AI 대화가 실제 부모와의 대화를 대신할 수 있으니, 실제 부모에게 물을 질문을 남긴다(p.16).
- 형태를 실시간 대화 인형에서 "손편지를 보내고 답장을 기다리는 팩스기"로 바꿨다(p.18).

**사용자 조사와 설계 원칙**
- 목적: 감성을 해치지 않으면서 끝까지 참여할 수 있는 기억 수집 방식 찾기. 부모·자녀 개별 시나리오 인터뷰, 수집 방식 8가지를 5점 척도로 비교, 카톡·종이 회상 미니 체험(p.25). 각 집단 4명(p.27-28).
- 결과: "하루 한 질문"과 "회상 대화형 AI"가 부모 의향은 높고 부담은 낮았다. 손글씨 기억 노트는 자녀 기대(4.5)는 높았지만 부모 의향(1.5)이 낮았다. 핵심 인사이트는 "손글씨 답장을 원하는 것과 손글씨로 기억을 입력하고 싶은 것은 다르다"이다. 자녀 의견으로는 공감만 원했는데 해결책을 받는 아쉬움, 실제 경험과 다른 답장이면 서비스 전체를 불신하게 된다는 우려가 나왔다(p.26-27).
- 설계 원칙 세 가지(p.28): ① 작성 부담을 줄인다(짧은 음성 대화, 기존 사진·편지·일기 활용) ② 부모다움의 단서(구체적 경험, 말투, 손글씨)를 살린다 ③ 신뢰와 공개 범위를 지킨다(AI는 정리·문장화에 우선 쓰고, 공유할 기억은 부모가 고른다). 잠정 방향이며 장기 효과는 별도 검증이 필요하다고 밝힌다.

**시스템 구조**
- 전체 구조는 부모 기록(기억 수집·정리) → 자녀 손편지(팩스 수신·문자 인식) → AI 처리(시점 판정·기억 검색) → 답장 생성·팩스 출력이다(p.31). MVP 범위는 A 부모 기록 앱 목업, B 가상 기억 데이터, C 데이터 가공과 답장 엔진, D 팩스 송수신 테스트(p.30).
- 기억 수집(p.32, p.34-36, p.42): 앱에서 AI가 묻고 부모가 답한다. 부모가 어렵거나 돌아가셨으면 자녀가 대신 입력한다. 사진·편지 업로드, 손글씨 샘플 수집, "자녀에게 보여주기" 토글이 있다. 원자료는 원본 보관 → 전처리(OCR, 화자 구분, 날짜·출처 태깅) → LLM 기억 카드 추출(사건·인물·감정·출처) → 말투 프로필 → 1024차원 임베딩(PostgreSQL + pgvector, 가족 ID로 조회) 순으로 처리한다. 시대 자료(사전·신문·위키)와 또래 대화·공감 연구도 함께 참고한다.
- 답장 엔진 7단계(p.32): 팩스를 텍스트로 바꾼 뒤 ① Persona 판정(몇 살의 부모인가) ② 기억 검색 ③ Prompt 조립(5블록 템플릿) ④ LLM 생성(부모 말투) ⑤ 근거 검증(근거 없는 말 제거) ⑥ 필체 렌더 → 팩스 ⑦ 실패 시 재생성.
- 엔진 세부(p.43-46): 편지 읽기(FoIP·클라우드 수신 → TIFF → 비율 보정 → VLM 전사 → 첫머리 호칭으로 부모 판정), 동갑 시점 `as_of`(편지 날짜 + 자녀 나이), 시점 고정 검색(as_of 이후 기억 제외, 개인 + 가족 공동 기억), 문장별 근거 카드 연결, 생성 후 검증(근거·시대착오 검사, 실패하면 수정 후 재검사), 편지가 이어질수록 대화 카드가 쌓여 중복 조언을 피함.
- 하드웨어(p.47-48): 중고 삼성 CF-375TP 팩스기의 급지 롤러·스캔부·조작부를 확인하고 전화선으로 연결했다. 우리 팩스기(스캔·출력) ↔ 전화선 ↔ 인터넷 팩스(번호 + API) ↔ AI 처리 서버 구조다.

**데모 페르소나**
- p.40-41: 가상 부모 2명. 김미정(1974, 서울 마포, 음반회사 기획팀, 2001.3 딸 서연)과 이순영(1971, 충북 청주, 여상 졸업·은행 창구, 1997.9 아들 지훈). 자녀 나이에 따라 그 나이의 엄마가 답한다. 인물은 가상이고 시대 사건은 실제에 맞췄다. p.41 마지막 줄에는 "서윤"이 섞여 있다.
- p.55(최종): 최은정. 1968년생, 서울 마포 망원동, 국문과를 나와 음반회사 기획. 말이 빠르고 잘 웃으며 뭐든 적어 둔다. 스스로 남과 비교하는 걸 안다. 재현의 엄마로 소개되고 손글씨 메모 사진이 함께 있다.

**팀 역할(p.58)과 협업(p.59)**
- 변재현: 발표자료 정리, AI 답장 엔진과 시스템 개발, 데이터 파이프라인 구성, 일정 조정
- 오서윤: 부모 기억 데이터 준비, 영상 편집·제작, 브랜딩
- 안여루: 팩스기 구동, 송수신·API 연동 테스트, 이론적 배경 조사
- 김유나: 기억 수집 앱 UI·목업, 사용자 조사 기획, 브랜딩·영상 스토리보드 제작과 출연
- 도구: Notion(협업 기록), Vercel(앱 배포), Git(버전 관리), Figma(브랜딩)

**브랜딩(p.51-53)**: facsimile → faximily. "A fax to your parents, back when they were walking this same road." 분홍색으로 따뜻함을, FAxiMILY에서 xi를 빼면 FAMILY, 픽셀 질감으로 과거에서 현재로 거슬러 오는 느낌을 표현했다.

**최종 결과와 한계, 향후 방향**
- 최종 결과물: 실물 팩스기(삼성 CF-375TP)로 손편지를 보내고 손글씨 답장을 받는 라이브 데모(p.2 사진, p.54-57), MVP까지 만든 테스트 출력물(p.49).
- 한계(p.62-63): 처음에는 기억과 말투 단서가 적어 실제 부모와 차이가 난다. 현재는 가상 데이터 기반이다. 장기 검증이 필요하다. 필체 재현이 정교하지 않다.
- 향후 방향(p.62-63): 기록이 쌓일수록 부모를 더 닮도록 누적 학습·보정, 실제 데이터 축적, 장기 검증, 부모 고유 필체 재현, 모든 세대를 아우르는 가족 대화의 매개, 사별 이후 사용 경험과 정서적 영향 연구.

---

### 3. PDF와 코드 대조표

| PDF에서 말한 것 | 코드에서 구현된 위치 | 상태 |
|---|---|---|
| 손편지를 FAxiMILY 번호로 팩스 전송, 서버 수신 (p.44, p.48) | `solapi_fax.py` (`fetch_solapi_inbox`, `receive_solapi_webhook`, `save_received_fax_event`), `fax_auto_reply.py` `poll_once` | 구현 |
| 팩스 TIFF 이미지 비율 보정 (p.44) | `solapi_fax._normalize_tiff_aspect`, `convert_tiff_to_pdf`, 엔진 1단계 `_jpeg`(DPI 보정) | 구현 |
| VLM으로 손글씨 전사 (p.44) | `steps/step1_read_child_letter.py` `read_photo` (180도 회전 재시도 `_needs_flip_retry`) | 구현 |
| 첫머리 호칭으로 답장할 부모 결정 (p.44) | `run_engine._send_to_addressee`, `materials_loader.family_for_letter` | 부분 (이름 호칭만. "엄마에게"는 기본 가족) |
| 동갑 시점 as_of = 편지 날짜 + 자녀 나이 (p.45) | `run_engine._age_from_letter_date`, `steps/step2_decide_parent_age.py` `decide`, `snapshots.json` | 구현 |
| ① Persona 판정 (p.32) | `steps/step2_decide_parent_age.py` | 구현 |
| ② 시점 고정 기억 검색, 1024차원 벡터 (p.32, p.45) | `steps/step3_search_memories.py`, `memory_store.py` (bge-m3 + pgvector, `occurred_on <= as_of`) | 구현 (DB가 없으면 대역) |
| 개인 기억 + 가족 공동 기억 검색 (p.45) | `memory_store.py`는 `family_id` 단위로 검색 | 미구현 (공동 기억 구분을 찾지 못함) |
| ③ Prompt 조립, 5블록 템플릿 (p.32) | `steps/step4_build_prompt.py`, `prompting/reply_v5.txt`와 부품 | 구현 (블록 구성은 v5로 확장됨) |
| ④ LLM으로 부모 말투 답장 (p.32) | `steps/step5_write_reply.py`, `claude_api.py`, `voice.json` | 구현 (temperature 대신 effort) |
| ⑤ 근거 검증, 시대착오 검사 (p.32, p.45) | `steps/step6_check_facts.py` (`find_problems`, `apply`), `answer_moment.py`, `Data_era/era_terms.json` | 구현 |
| 문장별 근거 카드 연결 (p.45) | `data_shapes`의 `cited`(답장 전체 단위 카드 id 목록) | 부분 (문장 단위 연결은 아님) |
| ⑥ 필체 렌더 → 팩스 (p.32) | `steps/step8_render_handwriting.py`, `letter_paper.py`, `fax_tiff.py` | 구현 (글꼴 기반) |
| ⑦ 실패 시 재생성 (p.32, p.45 "수정 → 재검사") | 6단계는 문장 교체 후 1회 재점검, 남으면 경고 | 부분 (재생성 루프 없음) |
| 편지가 이어질수록 쌓이는 대화 카드 (p.46) | `steps/step9_remember_letters.py`, `letter_thread.py`, 3단계 `talk_cards`, 4단계 `_closeness` | 구현 |
| 답장을 팩스로 회신 (p.5, p.48) | `fax_auto_reply._handle_item` → `SolapiClient.send_fax`, `solapi_fax.send_generated_fax` | 구현 |
| 부모 기록 수집 앱 (대화형 AI, 사진·손글씨 업로드) (p.33-38) | 저장소에서 찾지 못함. `apps/web` `/data`, `/memories`는 단순 텍스트 입력 | 미구현 (이 저장소 기준) |
| 원자료 전처리 → LLM 기억 카드 추출 → 말투 프로필 (p.32 ①~④, p.42) | 없음. 카드와 말투는 손으로 만든 JSON (`Data_families(demo)`) | 미구현 |
| "자녀에게 보여주기" 공개 범위 선택 (p.28, p.36) | `memory_store.py` 검색 조건 `visible_to_child` | 부분 (DB 필드와 필터만 있고 입력 UI는 없음) |
| 추측은 "해석"이라 밝히고 실제 부모에게 물을 질문 남기기 (p.16) | `draft`/`reply`의 `ps`(P.S. 질문), `reply_checks.py` P.S. 점검 | 부분 (P.S.는 구현. "해석" 표기 규칙은 지시문에서 확인 안 함) |
| 부모 고유 필체 재현 (p.36 손글씨 샘플, p.63) | `fonts/hands.json`(가족별 기성 글꼴), `paper_restyle.py`(Gemini 다듬기, 기본 off) | 미구현 |
| 데모 페르소나 김미정·이순영 (p.41) → 최은정 (p.55) | `Data_families(demo)` p01 최은정, p02 변정수, p03 김미정, p04 오상훈. 이순영 없음 | 부분 (데이터는 최종안 쪽, 테스트와 inkback 문서는 이전안 쪽) |
| 기록이 쌓일수록 학습·보정 (p.62) | 없음 | 미구현 (향후 과제) |
