import { useState } from "react";
import { api } from "../api";
import { Card, ErrorBox, StatusBadge, useAsync } from "../components/ui";

interface Props {
  operator: string;
  refreshKey: number;
  onChanged: () => void;
  onOpen: (type: string, key: string) => void;
}

const TARGET_KEY: Record<string, [string, string]> = {
  QuarantineLot: ["MaterialLot", "lot_id"],
  ReleaseLot: ["MaterialLot", "lot_id"],
  HoldProductionOrder: ["ProductionOrder", "prod_order_id"],
  RescheduleProductionOrder: ["ProductionOrder", "prod_order_id"],
};

export default function Inbox({ operator, refreshKey, onChanged, onOpen }: Props) {
  const pending = useAsync(() => api.actions("proposed"), [refreshKey]);
  const history = useAsync(() => api.actions(), [refreshKey]);
  const [error, setError] = useState<string | null>(null);

  const decide = async (id: number, decision: "approve" | "reject") => {
    setError(null);
    try {
      const note = decision === "reject" ? "운영자 반려" : undefined;
      await api.decide(id, decision, operator, note);
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const target = (type: string, params: Record<string, string>) => {
    const t = TARGET_KEY[type];
    return t ? <a onClick={() => onOpen(t[0], params[t[1]])}>{params[t[1]]}</a> : null;
  };

  return (
    <div className="stack">
      <Card title={`결재 대기 ${pending.data?.length ?? ""}`}>
        <ErrorBox error={error ?? pending.error} />
        {pending.data?.length === 0 && <p className="muted">결재할 제안이 없어요.</p>}
        {pending.data?.map((a) => (
          <div key={a.action_id} className="approval">
            <div>
              <div className="approval-title">
                #{a.action_id} <b>{a.action_type}</b> · {target(a.action_type, a.parameters)}
              </div>
              <div className="muted">
                제안: {a.proposed_by === "agent" ? "🤖 AI 에이전트" : a.proposed_by} · {new Date(a.created_at).toLocaleString("ko-KR")}
              </div>
              <div>사유: {a.parameters.reason}</div>
            </div>
            <div className="approval-buttons">
              <button
                className="primary"
                disabled={a.proposed_by === operator}
                title={a.proposed_by === operator ? "본인 제안은 다른 사람이 승인해야 해요" : ""}
                onClick={() => decide(a.action_id, "approve")}
              >
                승인
              </button>
              <button onClick={() => decide(a.action_id, "reject")}>반려</button>
            </div>
          </div>
        ))}
      </Card>
      <Card title="감사 로그 (모든 제안과 결정)">
        <table>
          <thead>
            <tr><th>#</th><th>액션</th><th>대상</th><th>상태</th><th>제안</th><th>결정</th><th>메모</th></tr>
          </thead>
          <tbody>
            {history.data?.map((a) => (
              <tr key={a.action_id}>
                <td>{a.action_id}</td>
                <td>{a.action_type}</td>
                <td>{target(a.action_type, a.parameters)}</td>
                <td><StatusBadge status={a.status} /></td>
                <td>{a.proposed_by}</td>
                <td>{a.decided_by ?? "-"}</td>
                <td className="muted">{a.note ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
