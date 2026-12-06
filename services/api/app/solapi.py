# (2026-11-30) @Gomchiiii SOLAPI 인증·문서 업로드·실제 팩스 발송 요청을 담당하는 API 클라이언트 파일입니다.

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx


SOLAPI_BASE_URL = "https://api.solapi.com"
MAX_FAX_FILE_SIZE = 20 * 1024 * 1024
SUPPORTED_FAX_EXTENSIONS = {
    ".bmp",
    ".doc",
    ".docx",
    ".gif",
    ".htm",
    ".html",
    ".hwp",
    ".jpg",
    ".pdf",
    ".ppt",
    ".pptx",
    ".tif",
    ".tiff",
    ".xls",
    ".xlsx",
}


class SolapiConfigurationError(RuntimeError):
    pass


class SolapiApiError(RuntimeError):
    pass


@dataclass(frozen=True)
class SolapiSettings:
    api_key: str
    api_secret: str
    fax_number: str

    @classmethod
    def from_environment(cls) -> "SolapiSettings":
        values = {
            "api_key": os.getenv("SOLAPI_API_KEY", "").strip(),
            "api_secret": os.getenv("SOLAPI_API_SECRET", "").strip(),
            "fax_number": os.getenv("SOLAPI_FAX_NUMBER", "").strip(),
        }
        missing = [name for name, value in values.items() if not value]
        if missing:
            variable_names = ", ".join(
                {
                    "api_key": "SOLAPI_API_KEY",
                    "api_secret": "SOLAPI_API_SECRET",
                    "fax_number": "SOLAPI_FAX_NUMBER",
                }[name]
                for name in missing
            )
            raise SolapiConfigurationError(
                f"SOLAPI 환경변수가 설정되지 않았습니다: {variable_names}"
            )
        return cls(**values)


@dataclass(frozen=True)
class SolapiSendResult:
    file_id: str
    group_id: str
    message_id: str
    status: str


@dataclass(frozen=True)
class SolapiReceivedFaxPage:
    items: list[dict[str, Any]]
    next_key: str | None


def normalize_solapi_number(value: str) -> str:
    stripped = value.strip()
    digits = re.sub(r"\D", "", stripped)
    if stripped.startswith("+82") and digits.startswith("82"):
        digits = "0" + digits[2:]
    if not digits:
        raise ValueError("팩스 번호를 확인해 주세요.")
    return digits


def normalize_solapi_fax_recipient(value: str) -> str:
    digits = normalize_solapi_number(value)
    if digits.startswith("050"):
        raise ValueError("SOLAPI 웹팩스는 050X 대역 번호를 지원하지 않습니다.")
    return digits


def build_authorization_header(
    api_key: str,
    api_secret: str,
    *,
    date_time: str | None = None,
    salt: str | None = None,
) -> str:
    request_time = date_time or datetime.now(timezone.utc).isoformat(
        timespec="milliseconds"
    ).replace("+00:00", "Z")
    request_salt = salt or secrets.token_hex(16)
    signature = hmac.new(
        api_secret.encode("utf-8"),
        f"{request_time}{request_salt}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return (
        "HMAC-SHA256 "
        f"apiKey={api_key}, date={request_time}, salt={request_salt}, "
        f"signature={signature}"
    )


class SolapiClient:
    def __init__(
        self,
        settings: SolapiSettings,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings
        self._owns_client = http_client is None
        self.http_client = http_client or httpx.Client(
            base_url=SOLAPI_BASE_URL,
            timeout=30.0,
        )

    def close(self) -> None:
        if self._owns_client:
            self.http_client.close()

    def __enter__(self) -> "SolapiClient":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, str | int] | None = None,
    ) -> dict[str, Any]:
        try:
            response = self.http_client.request(
                method,
                path,
                json=json,
                params=params,
                headers={
                    "Authorization": build_authorization_header(
                        self.settings.api_key,
                        self.settings.api_secret,
                    ),
                    "Content-Type": "application/json",
                },
            )
        except httpx.HTTPError as error:
            raise SolapiApiError(
                f"SOLAPI 네트워크 요청에 실패했습니다: {error}"
            ) from error
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            error_detail = ""
            try:
                error_payload = response.json()
                if isinstance(error_payload, dict):
                    error_detail = str(
                        error_payload.get("errorMessage")
                        or error_payload.get("message")
                        or error_payload.get("errorCode")
                        or ""
                    ).strip()
            except ValueError:
                error_detail = ""
            detail_suffix = f": {error_detail[:200]}" if error_detail else ""
            raise SolapiApiError(
                f"SOLAPI 요청이 실패했습니다. HTTP {response.status_code}{detail_suffix}"
            ) from error

        payload = response.json()
        if not isinstance(payload, dict):
            raise SolapiApiError("SOLAPI가 예상하지 못한 응답을 반환했습니다.")
        return payload

    def list_received_faxes(
        self,
        *,
        limit: int = 100,
        start_key: str | None = None,
    ) -> SolapiReceivedFaxPage:
        request_params: dict[str, str | int] = {"limit": limit}
        if start_key:
            request_params["startKey"] = start_key
        payload = self._request(
            "GET",
            "/fax/v1/received-faxes",
            params=request_params,
        )
        items = payload.get("list")
        if not isinstance(items, list) or not all(
            isinstance(item, dict) for item in items
        ):
            raise SolapiApiError("SOLAPI 수신함 목록 형식이 올바르지 않습니다.")
        next_key = payload.get("nextKey")
        return SolapiReceivedFaxPage(
            items=items,
            next_key=next_key if isinstance(next_key, str) and next_key else None,
        )

    def get_received_fax(self, received_fax_id: str) -> dict[str, Any]:
        safe_id = quote(received_fax_id, safe="")
        return self._request("GET", f"/fax/v1/received-faxs/{safe_id}")

    def upload_fax(self, document: bytes, file_name: str) -> str:
        if not document:
            raise ValueError("발송할 문서가 비어 있습니다.")
        if len(document) > MAX_FAX_FILE_SIZE:
            raise ValueError("팩스 문서는 20MB 이하여야 합니다.")

        extension = Path(file_name).suffix.lower()
        if extension not in SUPPORTED_FAX_EXTENSIONS:
            raise ValueError("SOLAPI에서 지원하지 않는 팩스 파일 형식입니다.")

        payload = self._request(
            "POST",
            "/storage/v1/files",
            json={
                "file": base64.b64encode(document).decode("ascii"),
                "type": "FAX",
                "name": Path(file_name).name[:100],
            },
        )
        file_id = payload.get("fileId")
        if not isinstance(file_id, str) or not file_id:
            raise SolapiApiError("SOLAPI 파일 ID를 받지 못했습니다.")
        return file_id

    def send_fax(
        self,
        recipient_number: str,
        document: bytes,
        file_name: str,
        *,
        request_id: str | None = None,
    ) -> SolapiSendResult:
        normalized_recipient = normalize_solapi_fax_recipient(recipient_number)
        normalized_sender = normalize_solapi_number(self.settings.fax_number)
        file_id: str | None = None
        group_id: str | None = None

        try:
            file_id = self.upload_fax(document, file_name)
            group_body: dict[str, Any] = {"strict": True}
            if request_id:
                group_body["customFields"] = {"requestId": request_id[:100]}

            group = self._request("POST", "/messages/v4/groups", json=group_body)
            group_id_value = group.get("groupId")
            if not isinstance(group_id_value, str) or not group_id_value:
                raise SolapiApiError("SOLAPI 그룹 ID를 받지 못했습니다.")
            group_id = group_id_value

            added = self._request(
                "PUT",
                f"/messages/v4/groups/{group_id}/messages",
                json={
                    "messages": [
                        {
                            "to": normalized_recipient,
                            "from": normalized_sender,
                            "type": "FAX",
                            "faxOptions": {"fileIds": [file_id]},
                            "customFields": (
                                {"requestId": request_id[:100]} if request_id else {}
                            ),
                        }
                    ]
                },
            )
            if added.get("errorCount") != 0:
                result_list = added.get("resultList")
                provider_message = ""
                if isinstance(result_list, list) and result_list:
                    provider_message = str(result_list[0].get("statusMessage", ""))
                suffix = f": {provider_message}" if provider_message else ""
                raise SolapiApiError(
                    f"SOLAPI가 팩스 메시지 접수를 거절했습니다{suffix}"
                )
            result_list = added.get("resultList")
            if not isinstance(result_list, list) or not result_list:
                raise SolapiApiError("SOLAPI 메시지 ID를 받지 못했습니다.")
            message_id = result_list[0].get("messageId")
            if not isinstance(message_id, str) or not message_id:
                raise SolapiApiError("SOLAPI 메시지 ID를 받지 못했습니다.")
        except Exception:
            if group_id:
                try:
                    self._request("DELETE", f"/messages/v4/groups/{group_id}")
                except Exception:
                    pass
            if file_id:
                try:
                    self._request("DELETE", f"/storage/v1/files/{file_id}")
                except Exception:
                    pass
            raise

        sent_group = self._request(
            "POST",
            f"/messages/v4/groups/{group_id}/send",
            json={},
        )
        return SolapiSendResult(
            file_id=file_id,
            group_id=group_id,
            message_id=message_id,
            status=str(sent_group.get("status", "SENDING")),
        )
