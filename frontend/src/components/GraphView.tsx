import cytoscape, { type Core } from "cytoscape";
import { useEffect, useRef } from "react";
import type { Graph } from "../api";

// One colour per object type so the picture is readable at a glance.
export const TYPE_COLORS: Record<string, string> = {
  Brand: "#8b5cf6",
  Supplier: "#f59e0b",
  Material: "#eab308",
  ShoeModel: "#6366f1",
  CustomerOrder: "#3b82f6",
  PurchaseOrder: "#f97316",
  MaterialLot: "#ef4444",
  ProductionLine: "#14b8a6",
  Machine: "#0ea5e9",
  ProductionOrder: "#22c55e",
  Inspection: "#64748b",
  Defect: "#dc2626",
};

interface Props {
  graph: Graph;
  focusId?: string;
  onSelect?: (type: string, key: string) => void;
}

export default function GraphView({ graph, focusId, onSelect }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);

  useEffect(() => {
    if (!ref.current) return;
    cy.current?.destroy();
    cy.current = cytoscape({
      container: ref.current,
      elements: [
        ...graph.nodes.map((n) => ({
          data: { id: n.id, label: n.title, type: n.type, key: n.key },
        })),
        ...graph.edges.map((e) => ({
          data: { id: e.id, source: e.source, target: e.target, label: e.type },
        })),
      ],
      style: [
        {
          selector: "node",
          style: {
            "background-color": (el) => TYPE_COLORS[el.data("type")] ?? "#94a3b8",
            label: "data(label)",
            "font-size": 9,
            color: "#334155",
            "text-valign": "bottom",
            "text-margin-y": 4,
            width: 18,
            height: 18,
          },
        },
        {
          selector: `node[id = "${focusId ?? ""}"]`,
          style: { width: 30, height: 30, "border-width": 3, "border-color": "#0f172a" },
        },
        {
          selector: "edge",
          style: {
            width: 1.2,
            "line-color": "#cbd5e1",
            "target-arrow-color": "#cbd5e1",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
            label: "data(label)",
            "font-size": 7,
            color: "#94a3b8",
            "text-rotation": "autorotate",
          },
        },
      ],
      layout: { name: "cose", animate: false, nodeRepulsion: () => 9000, idealEdgeLength: () => 70 },
    });
    cy.current.on("tap", "node", (evt) => {
      const d = evt.target.data();
      onSelect?.(d.type, d.key);
    });
    return () => cy.current?.destroy();
  }, [graph, focusId, onSelect]);

  return (
    <div>
      <div ref={ref} className="graph" />
      <div className="legend">
        {Array.from(new Set(graph.nodes.map((n) => n.type))).map((t) => (
          <span key={t}>
            <i style={{ background: TYPE_COLORS[t] ?? "#94a3b8" }} /> {t}
          </span>
        ))}
      </div>
    </div>
  );
}
