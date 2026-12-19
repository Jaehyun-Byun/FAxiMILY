# FAXAI

로컬 MVP 개발 환경입니다. 아래 명령은 Windows PowerShell 기준입니다.

## 필수 도구

- Node.js 22 이상
- npm
- [uv](https://docs.astral.sh/uv/)

## 최초 설치

프로젝트 루트에서 실행합니다.

```powershell
npm.cmd install
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe -r services\api\requirements.txt
uv pip install --python .venv\Scripts\python.exe -r inkback\requirements.txt
```

API 서버는 같은 Python으로 `inkback/api_generate.py`를 실행하므로 답장 엔진 패키지도 같은 `.venv`에 설치합니다. 두 파일을 따로 차례로 설치합니다(pillow 버전이 달라 한 번에 넣으면 충돌하고, 나중에 설치한 inkback 쪽 13.0.0이 남습니다. API 테스트는 이 상태에서도 통과합니다).

## 실행

PowerShell 창 두 개를 열어 각각 실행합니다.

웹:

```powershell
npm.cmd run dev:web
```

API:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir services\api
```

개발 테스트 화면을 사용할 때는 API를 다음처럼 실행합니다.

```powershell
$env:FAXAI_DEV_MODE="1"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir services\api
```

접속 주소:

- 웹: <http://localhost:5173>
- API 문서: <http://127.0.0.1:8000/docs>
- API 상태 확인: <http://127.0.0.1:8000/health>
- 개발 도구: <http://localhost:5173/dev>

## SOLAPI 실팩스

실제 팩스 기능은 SOLAPI를 사용합니다. 웹의 **팩스 발송** 메뉴에서 수신번호와 문서를 선택하면 실제 발송되며 요금이 발생할 수 있습니다.

- 연동·권한·웹훅 설명: [docs/solapi.md](docs/solapi.md)
- 새 개발기기 설치와 데이터 이전: [docs/new-device-setup.md](docs/new-device-setup.md)

`solapi.env`와 `.env`에는 비밀키가 들어가므로 Git에서 제외됩니다. 새 기기에서는 파일을 직접 안전하게 옮기거나 API 키를 다시 발급해야 합니다.

## 웹 빌드

```powershell
npm.cmd run build:web
```

## API 테스트

```powershell
cd services\api
..\..\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
cd ..\..
```

## Swagger API 문서

API 실행 후 <http://127.0.0.1:8000/docs>에 접속합니다. 사용할 API를 펼치고 `Try it out`, `Execute` 순서로 누르면 요청과 응답을 확인할 수 있습니다.

## 데이터 저장 위치

가족 기본정보와 편지·팩스 기록은 `data/*.db`에 생성됩니다. 수신 팩스 문서는 `data/faxes/`에 저장됩니다. 이 파일들은 개인정보를 포함할 수 있어 Git에서 제외됩니다.

## 프로젝트 구조

```text
FAXAI/
├─ apps/web/              # React 웹앱
├─ services/api/app/      # FastAPI 애플리케이션
├─ services/api/scripts/  # SOLAPI 점검·명시적 실발송 스크립트
├─ services/api/tests/    # API 자동 테스트
├─ data/                   # Git에서 제외되는 로컬 DB와 수신 문서
└─ docs/                  # 프로젝트 문서
```

macOS와 Linux에서는 `npm.cmd` 대신 `npm`, `.venv\Scripts\python.exe` 대신 `.venv/bin/python`을 사용합니다.
