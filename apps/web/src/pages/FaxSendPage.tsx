// (2026-11-30) @Gomchiiii SOLAPI 설정 상태를 확인하고 사용자가 선택한 문서를 실제 팩스로 발송하는 화면입니다.

import { FormEvent, useEffect, useState } from "react";

import "./FaxSendPage.css";


type SolapiConfiguration = {
  api_key_configured: boolean;
  api_secret_configured: boolean;
  fax_number_configured: boolean;
  webhook_secret_configured: boolean;
  webhook_path: string;
};

type FaxSendResult = {
  event: {
    id: number;
    remote_number: string;
    status: string;
  };
  provider_group_id: string;
  provider_message_id: string;
};

type GeneratedDocument = {
  run_id: string;
  file_name: string;
  size: number;
  generated_at: string;
};

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
const SOLAPI_STATUS_API_URL = `${API_BASE_URL}/fax/solapi/status`;
const FAX_SEND_API_URL = `${API_BASE_URL}/fax/send`;
const GENERATED_DOCUMENTS_API_URL = `${API_BASE_URL}/fax/generated-documents`;

const configurationItems = [
  { key: "api_key_configured", label: "API Key" },
  { key: "api_secret_configured", label: "API Secret" },
  { key: "fax_number_configured", label: "SOLAPI 팩스 전용 발신번호" },
  { key: "webhook_secret_configured", label: "Webhook Secret" },
] as const;

export function FaxSendPage() {
  const [configuration, setConfiguration] =
    useState<SolapiConfiguration | null>(null);
  const [recipientNumber, setRecipientNumber] = useState("");
  const [document, setDocument] = useState<File | null>(null);
  const [generatedDocuments, setGeneratedDocuments] = useState<GeneratedDocument[]>([]);
  const [selectedRunId, setSelectedRunId] = useState("");
  const [documentSource, setDocumentSource] = useState<"generated" | "upload">("generated");
  const [isSending, setIsSending] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [sendResult, setSendResult] = useState<FaxSendResult | null>(null);

  useEffect(() => {
    async function loadConfiguration() {
      try {
        const response = await fetch(SOLAPI_STATUS_API_URL);
        if (!response.ok) {
          throw new Error();
        }
        setConfiguration((await response.json()) as SolapiConfiguration);
      } catch {
        setErrorMessage("SOLAPI 설정 상태를 확인하지 못했습니다.");
      }
    }

    void loadConfiguration();

    async function loadGeneratedDocuments() {
      try {
        const response = await fetch(GENERATED_DOCUMENTS_API_URL);
        if (!response.ok) {
          throw new Error();
        }
        const documents = (await response.json()) as GeneratedDocument[];
        setGeneratedDocuments(documents);
        setSelectedRunId(documents[0]?.run_id ?? "");
      } catch {
        setErrorMessage("생성된 답장 목록을 불러오지 못했습니다.");
      }
    }

    void loadGeneratedDocuments();
  }, []);

  const isReady =
    configuration !== null &&
    configurationItems.every((item) => configuration[item.key]);

  async function sendFax(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage("");
    setSendResult(null);

    if (documentSource === "upload" && !document) {
      setErrorMessage("발송할 문서를 선택해 주세요.");
      return;
    }
    if (documentSource === "generated" && !selectedRunId) {
      setErrorMessage("먼저 생성된 답장 이미지를 선택해 주세요.");
      return;
    }
    if (!isReady) {
      setErrorMessage("SOLAPI 필수 설정을 먼저 완료해 주세요.");
      return;
    }
    if (recipientNumber.replace(/\D/g, "").startsWith("050")) {
      setErrorMessage(
        "SOLAPI 웹팩스는 모바일팩스를 포함한 050X 대역 번호를 지원하지 않습니다.",
      );
      return;
    }
    const selectedDocumentName =
      documentSource === "generated"
        ? generatedDocuments.find((item) => item.run_id === selectedRunId)?.run_id ?? "생성된 답장"
        : document?.name ?? "문서";
    if (
      !window.confirm(
        `${recipientNumber} 번호로 ${selectedDocumentName} 문서를 실제 발송할까요? 발송 요금이 부과될 수 있습니다.`,
      )
    ) {
      return;
    }

    setIsSending(true);
    try {
      const query = new URLSearchParams({ recipient_number: recipientNumber });
      let response: Response;
      if (documentSource === "generated") {
        response = await fetch(
          `${GENERATED_DOCUMENTS_API_URL}/${encodeURIComponent(selectedRunId)}/send?${query.toString()}`,
          { method: "POST" },
        );
      } else {
        query.set("file_name", document!.name);
        response = await fetch(`${FAX_SEND_API_URL}?${query.toString()}`, {
          method: "POST",
          headers: {
            "Content-Type": document!.type || "application/octet-stream",
          },
          body: document,
        });
      }
      const payload = (await response.json()) as
        | FaxSendResult
        | { detail?: string };
      if (!response.ok) {
        throw new Error(
          "detail" in payload && payload.detail
            ? payload.detail
            : "팩스 발송 요청에 실패했습니다.",
        );
      }
      setSendResult(payload as FaxSendResult);
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "팩스 발송 요청에 실패했습니다.",
      );
    } finally {
      setIsSending(false);
    }
  }

  return (
    <div className="page fax-send-page">
      <header className="page-header">
        <p className="eyebrow">FAX SEND</p>
        <h1>팩스 발송</h1>
        <p className="description">
          문서를 선택하고 SOLAPI를 통해 실제 팩스로 발송합니다.
        </p>
      </header>

      <section className="panel solapi-configuration">
        <div className="configuration-heading">
          <div>
            <h2>SOLAPI 연결 준비</h2>
            <p>비밀값은 표시하지 않고 설정 여부만 확인합니다.</p>
          </div>
          <strong className={isReady ? "ready" : "not-ready"}>
            {isReady ? "발송 가능" : "설정 필요"}
          </strong>
        </div>
        <div className="configuration-grid">
          {configurationItems.map((item) => {
            const configured = configuration?.[item.key] ?? false;
            return (
              <div className="configuration-item" key={item.key}>
                <span>{item.label}</span>
                <strong className={configured ? "configured" : "missing"}>
                  {configured ? "설정됨" : "미설정"}
                </strong>
              </div>
            );
          })}
        </div>
      </section>

      <form className="panel fax-send-form" onSubmit={sendFax}>
        <label>
          <span>수신 팩스번호</span>
          <input
            type="tel"
            required
            maxLength={30}
            placeholder="예: 02-1234-5678"
            value={recipientNumber}
            onChange={(event) => setRecipientNumber(event.target.value)}
          />
        </label>

        <fieldset className="document-source">
          <legend>발송 문서</legend>
          <div className="document-source-options">
            <label>
              <input
                type="radio"
                checked={documentSource === "generated"}
                onChange={() => setDocumentSource("generated")}
              />
              생성된 답장
            </label>
            <label>
              <input
                type="radio"
                checked={documentSource === "upload"}
                onChange={() => setDocumentSource("upload")}
              />
              직접 파일 선택
            </label>
          </div>
          {documentSource === "generated" ? (
            <label>
              <span>답장 생성 결과</span>
              <select
                required
                value={selectedRunId}
                onChange={(event) => setSelectedRunId(event.target.value)}
              >
                <option value="">생성된 답장이 없습니다</option>
                {generatedDocuments.map((item) => (
                  <option value={item.run_id} key={item.run_id}>
                    {item.run_id} · {new Date(item.generated_at).toLocaleString("ko-KR")}
                  </option>
                ))}
              </select>
              <small>팩스 전용 흑백 TIFF가 있으면 우선 발송하고, 이전 결과는 JPG를 사용합니다.</small>
            </label>
          ) : (
            <label>
              <span>파일 선택</span>
              <input
                type="file"
                required
                accept=".pdf,.tif,.tiff,.jpg,.hwp,.doc,.docx,.xls,.xlsx,.ppt,.pptx"
                onChange={(event) => setDocument(event.target.files?.[0] ?? null)}
              />
              <small>PDF 등 SOLAPI 지원 형식, 최대 20MB</small>
            </label>
          )}
        </fieldset>

        <button type="submit" disabled={!isReady || isSending}>
          {isSending ? "실제 발송 요청 중..." : "실제 팩스 발송"}
        </button>
        <small className="fax-recipient-notice">
          SOLAPI 웹팩스는 050X 대역 수신번호를 지원하지 않습니다.
        </small>
      </form>

      {errorMessage && <p className="fax-send-error">{errorMessage}</p>}

      {sendResult && (
        <section className="panel fax-send-result">
          <strong>팩스 발송이 접수되었습니다.</strong>
          <p>
            전송 결과는 단말 상태 화면에서 확인할 수 있습니다. 접수 상태는
            아직 최종 수신 성공을 의미하지 않습니다.
          </p>
          <dl>
            <div>
              <dt>내부 기록</dt>
              <dd>#{sendResult.event.id}</dd>
            </div>
            <div>
              <dt>SOLAPI 메시지 ID</dt>
              <dd>{sendResult.provider_message_id}</dd>
            </div>
          </dl>
        </section>
      )}
    </div>
  );
}
