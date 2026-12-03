import { useState } from "react";
import { api, type DelayImpact, type RootCause } from "../api";
import { Card, ErrorBox, RiskBadge, Stat } from "../components/ui";

interface Props {
  operator: string;
  onOpen: (type: string, key: string) => void;
  onProposed: () => void;
}

const DEFECT_TYPES = ["bond_gap", "stitching", "sole_crack", "color_mismatch", "dimension"];

export default function Scenarios({ operator, onOpen, onProposed }: Props) {
  return (
    <div className="stack">
      <DelayPanel onOpen={onOpen} />
      <RootCausePanel operator={operator} onOpen={onOpen} onProposed={onProposed} />
    </div>
  );
}

function DelayPanel({ onOpen }: { onOpen: Props["onOpen"] }) {
  const [supplier, setSupplier] = useState("SUP-EVA-1");
  const [days, setDays] = useState(5);
  const [data, setData] = useState<DelayImpact | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setData(await api.delayImpact(supplier, days));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="SC-1 · 공급사 납품이 늦어지면 어떤 주문이 위험한가?">
      <div className="toolbar">
        <label>
          공급사 ID <input value={supplier} onChange={(e) => setSupplier(e.target.value)} />
        </label>
        <label>
          지연 일수 <b>{days}일</b>
          <input type="range" min={1} max={20} value={days} onChange={(e) => setDays(+e.target.value)} />
        </label>
        <button className="primary" onClick={run} disabled={busy}>
          {busy ? "계산 중…" : "영향 분석"}
        </button>
      </div>
      <ErrorBox error={error} />
      {data && (
        <>
          <div className="stats">
            <Stat label="영향받는 생산오더" value={data.summary.affected_production_orders} />
            <Stat label="납기 지연" value={data.summary.late} tone={data.summary.late ? "bad" : ""} />
            <Stat label="빠듯함 (여유 3일 이하)" value={data.summary.tight} tone={data.summary.tight ? "warn" : ""} />
            <Stat label="영향 브랜드" value={data.summary.brands.join(", ") || "-"} />
          </div>
          <p className="muted">
            {data.supplier}의 미입고 발주: {data.open_purchase_orders.map((p) => `${p.po_id} (${p.promised_date})`).join(", ")}
          </p>
          <table>
            <thead>
              <tr>
                <th>위험</th><th>브랜드 · 고객주문</th><th>모델</th><th>자재 (발주)</th>
                <th>생산 시작</th><th>밀림</th><th>납기</th><th>남는 여유</th>
              </tr>
            </thead>
            <tbody>
              {data.impacts.map((i) => (
                <tr key={i.production_order} className={`row-${i.risk}`}>
                  <td><RiskBadge risk={i.risk} /></td>
                  <td>
                    {i.brand} · <a onClick={() => onOpen("CustomerOrder", i.customer_order)}>{i.customer_order}</a>
                  </td>
                  <td>{i.model}</td>
                  <td>{i.material} ({i.purchase_order})</td>
                  <td>{i.planned_start} → <b>{i.new_start}</b></td>
                  <td>+{i.slip_days}일</td>
                  <td>{i.due_date}</td>
                  <td className="num">{i.slack_days}일</td>
                </tr>
              ))}
              {data.impacts.length === 0 && (
                <tr><td colSpan={8} className="muted">영향받는 주문이 없어요.</td></tr>
              )}
            </tbody>
          </table>
        </>
      )}
    </Card>
  );
}

function RootCausePanel({ operator, onOpen, onProposed }: Props) {
  const [defect, setDefect] = useState("bond_gap");
  const [since, setSince] = useState("2026-11-01");
  const [until, setUntil] = useState("2026-12-01");
  const [data, setData] = useState<RootCause | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const run = async () => {
    setError(null);
    setNotice(null);
    try {
      setData(await api.rootCause(defect, since, until));
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const quarantine = async (lotId: string, lift: number | null) => {
    setError(null);
    try {
      const a = await api.propose(
        "QuarantineLot",
        { lot_id: lotId, reason: `${defect} 불량 ${lift ?? "?"}배 (원인 추적 결과)` },
        operator,
      );
      setNotice(`격리 제안 #${a.action_id}을 결재함에 올렸어요. 승인 전에는 아무것도 바뀌지 않아요.`);
      onProposed();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <Card title="SC-2 · 이 불량은 어디서 왔나?">
      <div className="toolbar">
        <label>
          불량 유형
          <select value={defect} onChange={(e) => setDefect(e.target.value)}>
            {DEFECT_TYPES.map((d) => <option key={d}>{d}</option>)}
          </select>
        </label>
        <label>시작 <input type="date" value={since} onChange={(e) => setSince(e.target.value)} /></label>
        <label>끝 <input type="date" value={until} onChange={(e) => setUntil(e.target.value)} /></label>
        <button className="primary" onClick={run}>원인 추적</button>
      </div>
      <ErrorBox error={error} />
      {notice && <div className="notice">✓ {notice}</div>}
      {data && (
        <>
          <p className="muted">
            검사한 생산오더 {data.inspected_orders}건, 해당 불량 {data.total_defects}건.
            배수(lift) = 이 로트를 쓴 오더의 평균 불량 ÷ 안 쓴 오더의 평균 불량. 원인 "후보"이지 확정이 아니에요.
          </p>
          <div className="grid2">
            <div>
              <h3>의심 자재 로트</h3>
              <table>
                <thead><tr><th>로트</th><th>자재 · 공급사</th><th>사용 오더</th><th>오더당 불량</th><th>배수</th><th /></tr></thead>
                <tbody>
                  {data.suspect_lots.map((l, idx) => (
                    <tr key={l.lot_id} className={idx === 0 ? "row-late" : ""}>
                      <td><a onClick={() => onOpen("MaterialLot", l.lot_id)}>{l.lot_id}</a></td>
                      <td>{l.material}<br /><span className="muted">{l.supplier}</span></td>
                      <td className="num">{l.orders_using}</td>
                      <td className="num">{l.defects_per_order} <span className="muted">vs {l.baseline_defects_per_order}</span></td>
                      <td className="num"><b>{l.lift ?? "∞"}×</b></td>
                      <td>
                        {l.lot_status === "available" ? (
                          <button onClick={() => quarantine(l.lot_id, l.lift)}>격리 제안</button>
                        ) : (
                          <span className="badge">{l.lot_status}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div>
              <h3>의심 설비</h3>
              <table>
                <thead><tr><th>설비</th><th>라인</th><th>불량</th><th>비중</th></tr></thead>
                <tbody>
                  {data.suspect_machines.map((m) => (
                    <tr key={m.machine_id}>
                      <td><a onClick={() => onOpen("Machine", m.machine_id)}>{m.machine_id}</a></td>
                      <td>{m.line}</td>
                      <td className="num">{m.defects}</td>
                      <td>
                        <div className="bar"><span style={{ width: `${m.share_of_attributed * 100}%` }} /></div>
                        {Math.round(m.share_of_attributed * 100)}%
                      </td>
                    </tr>
                  ))}
                  {data.suspect_machines.length === 0 && <tr><td colSpan={4} className="muted">설비가 기록된 불량이 없어요.</td></tr>}
                </tbody>
              </table>
              <h3>의심 공급사</h3>
              <table>
                <thead><tr><th>공급사</th><th>사용 오더</th><th>배수</th></tr></thead>
                <tbody>
                  {data.suspect_suppliers.map((s) => (
                    <tr key={s.supplier_id}>
                      <td><a onClick={() => onOpen("Supplier", s.supplier_id)}>{s.supplier}</a></td>
                      <td className="num">{s.orders_using}</td>
                      <td className="num">{s.lift ?? "∞"}×</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </Card>
  );
}
