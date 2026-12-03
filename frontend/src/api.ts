// Thin wrapper around the SoleGraph REST API. Every call goes through /api,
// which the dev server (vite.config.ts) or nginx forwards to FastAPI.

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new ApiError(res.status, body?.error?.message ?? body?.detail ?? res.statusText);
  }
  return body as T;
}

const qs = (params: Record<string, string | number | undefined>) =>
  new URLSearchParams(
    Object.entries(params)
      .filter(([, v]) => v !== undefined && v !== "")
      .map(([k, v]) => [k, String(v)]),
  ).toString();

export type Props = Record<string, string | number | boolean | null>;

export interface OntologySummary {
  object_types: { name: string; display_name: string; primary_key: string; properties: Record<string, { type: string; enum?: string[] }> }[];
  link_types: { name: string; from: string; to: string }[];
  action_types: { name: string; display_name: string; target: string; parameters: Record<string, { type: string; required: boolean }> }[];
}

export interface ObjectList {
  type: string;
  total: number;
  items: Props[];
}

export interface ObjectDetail {
  type: string;
  key: string;
  title: string;
  properties: Props;
  links: { link: string; direction: "in" | "out"; count: number }[];
}

export interface Graph {
  nodes: { id: string; type: string; key: string; title: string }[];
  edges: { id: string; source: string; target: string; type: string }[];
}

export interface DelayImpact {
  supplier: string;
  delay_days: number;
  open_purchase_orders: { po_id: string; promised_date: string }[];
  summary: { affected_production_orders: number; late: number; tight: number; brands: string[] };
  impacts: {
    brand: string; customer_order: string; model: string; production_order: string;
    material: string; purchase_order: string; planned_start: string; new_start: string;
    slip_days: number; due_date: string; slack_days: number; risk: "late" | "tight" | "ok";
  }[];
}

export interface RootCause {
  inspected_orders: number;
  total_defects: number;
  suspect_lots: { lot_id: string; material: string; supplier: string; lot_status: string; orders_using: number; defects_per_order: number; baseline_defects_per_order: number; lift: number | null }[];
  suspect_suppliers: { supplier_id: string; supplier: string; orders_using: number; lift: number | null }[];
  suspect_machines: { machine_id: string; line: string; defects: number; share_of_attributed: number }[];
  unattributed_defects: number;
}

export interface Action {
  action_id: number;
  action_type: string;
  parameters: Record<string, string>;
  status: "proposed" | "approved" | "rejected" | "applied" | "failed";
  proposed_by: string;
  decided_by: string | null;
  note: string | null;
  created_at: string;
  decided_at: string | null;
}

export interface AgentReply {
  answer: string;
  trace: { tool: string; arguments: Record<string, unknown>; ok: boolean; result_preview: string }[];
  proposed_actions: number[];
  provider: string;
}

export interface DocHit {
  doc_id: string;
  doc_title: string;
  section: string;
  content: string;
  score: number;
}

export const api = {
  ontology: () => request<OntologySummary>("/ontology"),
  objects: (type: string, filters: Record<string, string>, limit = 50, offset = 0) =>
    request<ObjectList>(`/objects/${type}?${qs({ ...filters, limit, offset })}`),
  object: (type: string, key: string) => request<ObjectDetail>(`/objects/${type}/${encodeURIComponent(key)}`),
  neighbors: (type: string, key: string, depth = 1) =>
    request<Graph>(`/objects/${type}/${encodeURIComponent(key)}/neighbors?${qs({ depth })}`),
  delayImpact: (supplier_id: string, delay_days: number) =>
    request<DelayImpact>(`/functions/supplier-delay-impact?${qs({ supplier_id, delay_days })}`),
  rootCause: (defect_type: string, since: string, until: string) =>
    request<RootCause>(`/functions/defect-root-cause?${qs({ defect_type, since, until })}`),
  actions: (status?: string) => request<Action[]>(`/actions?${qs({ status, limit: 100 })}`),
  propose: (type: string, parameters: Record<string, string>, proposed_by: string) =>
    request<Action>(`/actions/${type}`, {
      method: "POST",
      body: JSON.stringify({ parameters, proposed_by }),
    }),
  decide: (id: number, decision: "approve" | "reject", decided_by: string, note?: string) =>
    request<Action>(`/actions/${id}/${decision}`, {
      method: "POST",
      body: JSON.stringify({ decided_by, note }),
    }),
  searchDocs: (q: string) => request<{ results: DocHit[] }>(`/documents/search?${qs({ q, k: 4 })}`),
  chat: (message: string, history: { role: "user" | "assistant"; content: string }[]) =>
    request<AgentReply>("/agent/chat", { method: "POST", body: JSON.stringify({ message, history }) }),
};
