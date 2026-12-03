import { useState } from "react";
import { api, type AgentReply } from "../api";
import { ErrorBox } from "../components/ui";

interface Turn {
  role: "user" | "assistant";
  content: string;
  reply?: AgentReply;
}

const EXAMPLES = [
  "11월에 접착 불량(bond_gap)이 늘었어. 원인 후보와 매뉴얼상 조치를 알려줘.",
  "SUP-EVA-1 납품이 5일 늦어지면 어떤 고객 주문이 위험해?",
  "재봉 불량이 한 설비에 몰리면 어떻게 해야 해?",
];

export default function Agent({ onProposed, onOpenInbox }: { onProposed: () => void; onOpenInbox: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const send = async (text: string) => {
    if (!text.trim() || busy) return;
    const history = turns.map(({ role, content }) => ({ role, content }));
    setTurns((t) => [...t, { role: "user", content: text }]);
    setInput("");
    setBusy(true);
    setError(null);
    try {
      const reply = await api.chat(text, history);
      setTurns((t) => [...t, { role: "assistant", content: reply.answer, reply }]);
      if (reply.proposed_actions.length) onProposed();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="chat">
      <div className="chat-log">
        {turns.length === 0 && (
          <div className="empty">
            <p>공장 데이터와 매뉴얼을 근거로 답하는 AI예요. 조치는 <b>제안만</b> 하고, 승인은 결재함에서 사람이 해요.</p>
            {EXAMPLES.map((e) => (
              <button key={e} className="example" onClick={() => send(e)}>{e}</button>
            ))}
          </div>
        )}
        {turns.map((t, i) => (
          <div key={i} className={`bubble ${t.role}`}>
            <div className="bubble-text">{t.content}</div>
            {t.reply && t.reply.trace.length > 0 && (
              <details className="trace">
                <summary>근거: 도구 {t.reply.trace.length}번 사용 ({t.reply.provider})</summary>
                <ol>
                  {t.reply.trace.map((s, j) => (
                    <li key={j} className={s.ok ? "" : "failed"}>
                      <code>{s.tool}</code> {JSON.stringify(s.arguments)}
                      <pre>{s.result_preview}</pre>
                    </li>
                  ))}
                </ol>
              </details>
            )}
            {t.reply && t.reply.proposed_actions.length > 0 && (
              <div className="notice">
                AI가 조치 {t.reply.proposed_actions.map((id) => `#${id}`).join(", ")}을 제안했어요.{" "}
                <a onClick={onOpenInbox}>결재함에서 확인 →</a>
              </div>
            )}
          </div>
        ))}
        {busy && <div className="bubble assistant thinking">생각하는 중… (도구를 사용하고 있어요)</div>}
        <ErrorBox error={error} />
      </div>
      <form
        className="chat-input"
        onSubmit={(e) => {
          e.preventDefault();
          void send(input);
        }}
      >
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="공장에 대해 물어보세요" disabled={busy} />
        <button className="primary" disabled={busy || !input.trim()}>보내기</button>
      </form>
    </div>
  );
}
