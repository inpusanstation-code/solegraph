import { useCallback, useState } from "react";
import { api } from "./api";
import { ErrorBox, useAsync } from "./components/ui";
import Agent from "./pages/Agent";
import Explorer from "./pages/Explorer";
import Inbox from "./pages/Inbox";
import Scenarios from "./pages/Scenarios";

const USERS = [
  { id: "kim.qa", label: "김품질 (품질 담당)" },
  { id: "lee.manager", label: "이팀장 (품질팀장)" },
];

type Tab = "scenarios" | "explorer" | "agent" | "inbox";

const TABS: { id: Tab; label: string; hint: string }[] = [
  { id: "scenarios", label: "분석", hint: "납품 지연 · 불량 원인" },
  { id: "explorer", label: "탐색기", hint: "객체와 관계도" },
  { id: "agent", label: "AI 에이전트", hint: "질문하기" },
  { id: "inbox", label: "결재함", hint: "승인 · 감사 로그" },
];

export default function App() {
  const [tab, setTab] = useState<Tab>("scenarios");
  const [selected, setSelected] = useState<{ type: string; key: string } | null>(null);
  const [operator, setOperator] = useState(USERS[0].id);
  const [refreshKey, setRefreshKey] = useState(0);
  const ontology = useAsync(() => api.ontology(), []);
  const pending = useAsync(() => api.actions("proposed"), [refreshKey]);

  const open = useCallback((type: string, key: string) => {
    setSelected({ type, key });
    setTab("explorer");
  }, []);
  const bump = useCallback(() => setRefreshKey((k) => k + 1), []);

  return (
    <div className="app">
      <nav className="sidebar">
        <div className="brand">
          SoleGraph
          <small>신발 공장 온톨로지 콘솔</small>
        </div>
        {TABS.map((t) => (
          <button key={t.id} className={tab === t.id ? "active" : ""} onClick={() => setTab(t.id)}>
            <span>
              {t.label}
              {t.id === "inbox" && !!pending.data?.length && <span className="count">{pending.data.length}</span>}
            </span>
            <small>{t.hint}</small>
          </button>
        ))}
        <label className="operator">
          로그인 사용자
          <select value={operator} onChange={(e) => setOperator(e.target.value)}>
            {USERS.map((u) => (
              <option key={u.id} value={u.id}>{u.label}</option>
            ))}
          </select>
          <small>제안한 사람은 자기 제안을 승인할 수 없어요.</small>
        </label>
      </nav>
      <main>
        <ErrorBox error={ontology.error && `API에 연결할 수 없어요: ${ontology.error}`} />
        {tab === "scenarios" && <Scenarios operator={operator} onOpen={open} onProposed={bump} />}
        {tab === "explorer" && ontology.data && (
          <Explorer ontology={ontology.data} selected={selected} onSelect={open} />
        )}
        {tab === "agent" && <Agent onProposed={bump} onOpenInbox={() => setTab("inbox")} />}
        {tab === "inbox" && <Inbox operator={operator} refreshKey={refreshKey} onChanged={bump} onOpen={open} />}
      </main>
    </div>
  );
}
