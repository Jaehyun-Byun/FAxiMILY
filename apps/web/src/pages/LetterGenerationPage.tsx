// (2026-11-25) @Gomchiiii 임의 한국어 답장을 생성하고 자동 보관 결과를 보여주는 화면을 정의하는 파일입니다.

import { useState } from "react";

import "./LetterGenerationPage.css";


type GeneratedLetter = {
  id: number;
  content: string;
  generated_at: string;
  run_id: string;
  image_file: string;
};

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
const LETTER_API_URL = `${API_BASE_URL}/letters/inkback`;

export function LetterGenerationPage() {
  const [letter, setLetter] = useState<GeneratedLetter | null>(null);
  const [content, setContent] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  async function generateLetter() {
    setIsGenerating(true);
    setErrorMessage("");

    try {
      if (!content.trim()) {
        throw new Error("편지 내용을 입력해 주세요.");
      }
      const response = await fetch(LETTER_API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content, family_id: "p01", child_age: 25 }),
      });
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
        <textarea
          value={content}
          onChange={(event) => setContent(event.target.value)}
          rows={8}
          placeholder="p01 가족에게 보낼 편지 내용을 입력하세요."
        />
        <div className="generation-actions">
          <span>가족 p01 · 자녀 나이 25세</span>
          <button type="button" disabled={isGenerating} onClick={generateLetter}>
            {isGenerating ? "Inkback 답장 생성 중..." : "Inkback 답장 생성"}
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
