// (2026-11-25) @Gomchiiii 임의 한국어 답장을 생성하고 자동 보관 결과를 보여주는 화면을 정의하는 파일입니다.

import { useCallback, useEffect, useState } from "react";

import "./LetterGenerationPage.css";


type GeneratedLetter = {
  id: number;
  content: string;
  generated_at: string;
  run_id: string;
  image_file: string;
};

type ReceivedFax = {
  id: number;
  direction: "incoming" | "outgoing";
  remote_number: string;
  text: string;
  created_at: string;
  document_path: string | null;
};

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
const LETTER_API_URL = `${API_BASE_URL}/letters/inkback`;
const FAX_EVENTS_API_URL = `${API_BASE_URL}/fax/events`;
const FAX_SYNC_API_URL = `${API_BASE_URL}/fax/solapi/sync-inbox`;

export function LetterGenerationPage() {
  const [letter, setLetter] = useState<GeneratedLetter | null>(null);
  const [content, setContent] = useState("");
  const [source, setSource] = useState<"text" | "fax">("text");
  const [receivedFaxes, setReceivedFaxes] = useState<ReceivedFax[]>([]);
  const [selectedFaxId, setSelectedFaxId] = useState("");
  const [isSyncing, setIsSyncing] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const loadReceivedFaxes = useCallback(async () => {
    const response = await fetch(FAX_EVENTS_API_URL);
    if (!response.ok) {
      throw new Error("수신 팩스 목록을 불러오지 못했습니다.");
    }
    const events = (await response.json()) as ReceivedFax[];
    const incoming = events.filter(
      (event) => event.direction === "incoming" && event.document_path,
    );
    setReceivedFaxes(incoming);
    setSelectedFaxId((current) => current || String(incoming[0]?.id ?? ""));
  }, []);

  useEffect(() => {
    void loadReceivedFaxes().catch(() => undefined);
  }, [loadReceivedFaxes]);

  async function syncInbox() {
    setIsSyncing(true);
    setErrorMessage("");
    try {
      const response = await fetch(FAX_SYNC_API_URL, { method: "POST" });
      const payload = (await response.json()) as { detail?: string };
      if (!response.ok) {
        throw new Error(payload.detail ?? "수신함 동기화에 실패했습니다.");
      }
      await loadReceivedFaxes();
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "수신함 동기화에 실패했습니다.");
    } finally {
      setIsSyncing(false);
    }
  }

  async function generateLetter() {
    setIsGenerating(true);
    setErrorMessage("");

    try {
      if (source === "text" && !content.trim()) {
        throw new Error("편지 내용을 입력해 주세요.");
      }
      if (source === "fax" && !selectedFaxId) {
        throw new Error("Inkback에 넣을 수신 팩스를 선택해 주세요.");
      }
      const response = await fetch(
        source === "fax" ? `${LETTER_API_URL}/from-fax` : LETTER_API_URL,
        {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(
          source === "fax"
            ? { event_id: Number(selectedFaxId), family_id: "p01", child_age: 25 }
            : { content, family_id: "p01", child_age: 25 },
        ),
      },
      );
      if (!response.ok) {
        const payload = (await response.json()) as { detail?: string };
        throw new Error(payload.detail ?? "편지를 생성하지 못했습니다.");
      }
      setLetter((await response.json()) as GeneratedLetter);
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "편지를 생성하지 못했습니다.",
      );
    } finally {
      setIsGenerating(false);
    }
  }

  return (
    <div className="page letter-generation-page">
      <header className="page-header">
        <p className="eyebrow">LETTER GENERATION</p>
        <h1>편지 생성</h1>
        <p className="description">
          받은 편지를 Inkback에 전달해 p01 가족의 25세 시점 답장 이미지를 만듭니다.
        </p>
      </header>

      <section className="panel letter-generator">
        <div>
          <h2>받은 편지</h2>
          <p>답장이 완성되면 팩스 발송 화면의 생성된 답장 목록에 표시됩니다.</p>
        </div>
        <div className="letter-source-options">
          <label>
            <input type="radio" checked={source === "text"} onChange={() => setSource("text")} />
            직접 입력
          </label>
          <label>
            <input type="radio" checked={source === "fax"} onChange={() => setSource("fax")} />
            팩스로 받은 편지
          </label>
        </div>
        {source === "text" ? (
          <textarea
            value={content}
            onChange={(event) => setContent(event.target.value)}
            rows={8}
            placeholder="p01 가족에게 보낼 편지 내용을 입력하세요."
          />
        ) : (
          <div className="received-fax-picker">
            <div className="received-fax-toolbar">
              <label>
                <span>수신 팩스</span>
                <select value={selectedFaxId} onChange={(event) => setSelectedFaxId(event.target.value)}>
                  <option value="">사용할 수 있는 수신 팩스가 없습니다</option>
                  {receivedFaxes.map((fax) => (
                    <option key={fax.id} value={fax.id}>
                      수신 #{fax.id} · {fax.remote_number} · {new Date(fax.created_at).toLocaleString("ko-KR")}
                    </option>
                  ))}
                </select>
              </label>
              <button type="button" className="secondary" onClick={syncInbox} disabled={isSyncing}>
                {isSyncing ? "조회 중..." : "수신함 조회"}
              </button>
            </div>
            {selectedFaxId && (
              <a href={`${API_BASE_URL}/fax/events/${selectedFaxId}/document`} target="_blank" rel="noreferrer">
                선택한 수신 문서 확인
              </a>
            )}
            <small>PDF·TIFF 팩스를 Inkback이 읽어 글자로 옮긴 뒤 답장을 만듭니다.</small>
          </div>
        )}
        <div className="generation-actions">
          <span>가족 p01 · 자녀 나이 25세</span>
          <button type="button" disabled={isGenerating} onClick={generateLetter}>
            {isGenerating ? "Inkback 답장 생성 중..." : source === "fax" ? "수신 팩스로 답장 생성" : "Inkback 답장 생성"}
          </button>
        </div>
      </section>

      {errorMessage && <p className="letter-error">{errorMessage}</p>}

      {letter && (
        <section className="panel generated-letter">
          <div className="letter-meta">
            <span>보관 번호 #{letter.id}</span>
            <time dateTime={letter.generated_at}>
              {new Date(letter.generated_at).toLocaleString("ko-KR")}
            </time>
          </div>
          <p>{letter.content}</p>
          <small>생성과 동시에 archive.db에 저장되었습니다.</small>
          <a href="/fax/send">이 답장을 팩스로 보내기</a>
        </section>
      )}
    </div>
  );
}
