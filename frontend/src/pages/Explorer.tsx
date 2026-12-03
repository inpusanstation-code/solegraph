import { useCallback, useEffect, useState } from "react";
import { api, type Graph, type ObjectDetail, type OntologySummary } from "../api";
import GraphView, { TYPE_COLORS } from "../components/GraphView";
import { Card, ErrorBox, useAsync } from "../components/ui";

interface Props {
  ontology: OntologySummary;
  selected: { type: string; key: string } | null;
  onSelect: (type: string, key: string) => void;
}

export default function Explorer({ ontology, selected, onSelect }: Props) {
  const [type, setType] = useState(selected?.type ?? "MaterialLot");
  const [filterProp, setFilterProp] = useState("");
  const [filterValue, setFilterValue] = useState("");
  const [page, setPage] = useState(0);
  const objType = ontology.object_types.find((o) => o.name === type)!;

  useEffect(() => {
    if (selected) setType(selected.type);
  }, [selected]);

  const filters = filterProp && filterValue ? { [filterProp]: filterValue } : {};
  const list = useAsync(() => api.objects(type, filters, 25, page * 25), [type, filterProp, filterValue, page]);

  return (
    <div className="explorer">
      <aside className="types">
        {ontology.object_types.map((o) => (
          <button
            key={o.name}
            className={o.name === type ? "active" : ""}
            onClick={() => {
              setType(o.name);
              setFilterProp("");
              setFilterValue("");
              setPage(0);
            }}
          >
            <i style={{ background: TYPE_COLORS[o.name] }} />
            {o.display_name}
            <span className="muted">{o.name}</span>
          </button>
        ))}
      </aside>
      <div className="stack">
        {selected && <Detail selected={selected} onSelect={onSelect} />}
        <Card
          title={`${objType.display_name} 목록`}
          actions={<span className="muted">{list.data ? `${list.data.total}개` : ""}</span>}
        >
          <div className="toolbar">
            <label>
              조건
              <select value={filterProp} onChange={(e) => { setFilterProp(e.target.value); setFilterValue(""); setPage(0); }}>
                <option value="">(전체)</option>
                {Object.keys(objType.properties).map((p) => <option key={p}>{p}</option>)}
              </select>
            </label>
            {filterProp && (objType.properties[filterProp].enum ? (
              <select value={filterValue} onChange={(e) => { setFilterValue(e.target.value); setPage(0); }}>
                <option value="">선택</option>
                {objType.properties[filterProp].enum!.map((v) => <option key={v}>{v}</option>)}
              </select>
            ) : (
              <input placeholder="값 (정확히 일치)" value={filterValue} onChange={(e) => { setFilterValue(e.target.value); setPage(0); }} />
            ))}
          </div>
          <ErrorBox error={list.error} />
          <div className="table-scroll">
            <table>
              <thead>
                <tr>{Object.keys(objType.properties).map((p) => <th key={p}>{p}</th>)}</tr>
              </thead>
              <tbody>
                {list.data?.items.map((item) => {
                  const key = String(item[objType.primary_key]);
                  return (
                    <tr
                      key={key}
                      className={`clickable ${selected?.key === key ? "selected" : ""}`}
                      onClick={() => onSelect(type, key)}
                    >
                      {Object.keys(objType.properties).map((p) => <td key={p}>{String(item[p] ?? "")}</td>)}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="pager">
            <button disabled={page === 0} onClick={() => setPage(page - 1)}>← 이전</button>
            <span>{page + 1} / {list.data ? Math.max(1, Math.ceil(list.data.total / 25)) : 1}</span>
            <button disabled={!list.data || (page + 1) * 25 >= list.data.total} onClick={() => setPage(page + 1)}>다음 →</button>
          </div>
        </Card>
      </div>
    </div>
  );
}

function Detail({ selected, onSelect }: { selected: { type: string; key: string }; onSelect: Props["onSelect"] }) {
  const [depth, setDepth] = useState(1);
  const [detail, setDetail] = useState<ObjectDetail | null>(null);
  const [graph, setGraph] = useState<Graph | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
    Promise.all([api.object(selected.type, selected.key), api.neighbors(selected.type, selected.key, depth)])
      .then(([d, g]) => {
        setDetail(d);
        setGraph(g);
      })
      .catch((e) => setError(e.message));
  }, [selected, depth]);

  const select = useCallback((t: string, k: string) => onSelect(t, k), [onSelect]);

  return (
    <Card
      title={<>{selected.type} · {selected.key}</>}
      actions={
        <label className="muted">
          관계 깊이
          <select value={depth} onChange={(e) => setDepth(+e.target.value)}>
            <option value={1}>1단계</option>
            <option value={2}>2단계</option>
            <option value={3}>3단계</option>
          </select>
        </label>
      }
    >
      <ErrorBox error={error} />
      {detail && graph && (
        <div className="grid-detail">
          <div>
            <h3>속성</h3>
            <dl className="props">
              {Object.entries(detail.properties).map(([k, v]) => (
                <div key={k}><dt>{k}</dt><dd>{String(v ?? "-")}</dd></div>
              ))}
            </dl>
            <h3>연결</h3>
            <ul className="links">
              {detail.links.map((l) => (
                <li key={l.link + l.direction}>
                  {l.direction === "out" ? "→" : "←"} {l.link} <b>{l.count}</b>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h3>관계도 <span className="muted">(점을 누르면 그 물건으로 이동)</span></h3>
            <GraphView graph={graph} focusId={`${selected.type}:${selected.key}`} onSelect={select} />
          </div>
        </div>
      )}
    </Card>
  );
}
