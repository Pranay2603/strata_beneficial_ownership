import { useEffect, useMemo, useRef } from "react";
import { useNavigate } from "react-router-dom";
import cytoscape from "cytoscape";
import dagre from "cytoscape-dagre";
import type { GraphView } from "../api/types";
import { percent } from "../lib/format";

cytoscape.use(dagre);

/**
 * The ownership cascade.
 *
 * Laid out top-down with dagre rather than with a force simulation. Ownership
 * is a hierarchy: ultimate owners belong at the top and the company under
 * examination at the bottom, and the vertical position of a node should mean
 * something. A force layout would arrange the same data as an undifferentiated
 * cloud and throw that information away.
 *
 * Edge thickness encodes the size of each holding, so the controlling route
 * through a structure is visible before reading a single label.
 */
export function GraphCanvas({
  graph,
  highlightPath,
  className = "",
}: {
  graph: GraphView;
  highlightPath?: string[] | null;
  className?: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);
  const navigate = useNavigate();

  const elements = useMemo<cytoscape.ElementDefinition[]>(
    () => [
      ...graph.nodes.map((node) => ({
        data: {
          id: node.id,
          label: node.name,
          type: node.type,
          jurisdiction: node.jurisdiction ?? "",
        },
        classes: [
          node.type === "Person" ? "person" : "company",
          node.is_root ? "root" : "",
          node.is_sanctioned ? "sanctioned" : "",
          node.is_pep && !node.is_sanctioned ? "pep" : "",
        ]
          .filter(Boolean)
          .join(" "),
      })),
      ...graph.edges.map((edge) => ({
        data: {
          id: edge.id,
          source: edge.source,
          target: edge.target,
          label: percent(edge.percentage, 1),
          weight: edge.percentage,
        },
      })),
    ],
    [graph],
  );

  useEffect(() => {
    if (!containerRef.current) return;

    const cy = cytoscape({
      container: containerRef.current,
      elements,
      style: STYLESHEET,
      layout: LAYOUT,
      minZoom: 0.2,
      maxZoom: 2.5,
      wheelSensitivity: 0.2,
    });

    cy.on("tap", "node", (event) => {
      const id = event.target.id() as string;
      const node = graph.nodes.find((candidate) => candidate.id === id);
      if (!node || node.is_root) return;
      navigate(
        node.type === "Company"
          ? `/company/${encodeURIComponent(id)}`
          : `/person/${encodeURIComponent(id)}`,
      );
    });

    // Hovering a node dims everything not connected to it, which is the only
    // practical way to read a dense structure.
    cy.on("mouseover", "node", (event) => {
      const neighbourhood = event.target.closedNeighborhood();
      cy.elements().difference(neighbourhood).addClass("dimmed");
      neighbourhood.addClass("focused");
    });
    cy.on("mouseout", "node", () => {
      cy.elements().removeClass("dimmed focused");
    });

    cy.ready(() => cy.fit(undefined, 40));
    cyRef.current = cy;

    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [elements, graph.nodes, navigate]);

  // Highlighting a chain selected elsewhere on the page (an owner's route).
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;

    cy.elements().removeClass("trace trace-dim");
    if (!highlightPath || highlightPath.length < 2) return;

    const ids = new Set(highlightPath);
    const edgeIds = new Set<string>();
    for (let index = 0; index < highlightPath.length - 1; index += 1) {
      edgeIds.add(`${highlightPath[index]}->${highlightPath[index + 1]}`);
    }

    cy.elements().forEach((element) => {
      const id = element.id();
      const isOnPath = element.isNode() ? ids.has(id) : edgeIds.has(id);
      element.addClass(isOnPath ? "trace" : "trace-dim");
    });
  }, [highlightPath]);

  const fit = () => cyRef.current?.animate({ fit: { eles: "", padding: 40 } }, { duration: 200 });
  const zoom = (factor: number) => {
    const cy = cyRef.current;
    if (cy) cy.zoom({ level: cy.zoom() * factor, renderedPosition: centreOf(cy) });
  };

  return (
    <div className={`relative ${className}`}>
      <div ref={containerRef} className="h-full w-full" />

      <div className="absolute right-3 top-3 flex flex-col gap-1">
        <CanvasButton label="Zoom in" onClick={() => zoom(1.3)}>+</CanvasButton>
        <CanvasButton label="Zoom out" onClick={() => zoom(1 / 1.3)}>−</CanvasButton>
        <CanvasButton label="Fit to view" onClick={fit}>
          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" strokeWidth="2"
               stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M4 9V5.5A1.5 1.5 0 0 1 5.5 4H9M15 4h3.5A1.5 1.5 0 0 1 20 5.5V9M20 15v3.5a1.5 1.5 0 0 1-1.5 1.5H15M9 20H5.5A1.5 1.5 0 0 1 4 18.5V15" />
          </svg>
        </CanvasButton>
      </div>

      <Legend />

      {graph.truncated && (
        <p className="absolute bottom-3 right-3 rounded-md bg-amber-50 px-2 py-1 text-[11px]
                      text-amber-800 ring-1 ring-inset ring-amber-600/20">
          View truncated — structure exceeds the display limit
        </p>
      )}
    </div>
  );
}

function centreOf(cy: cytoscape.Core) {
  const { w, h } = cy.extent() as unknown as { w: number; h: number };
  return { x: (w ?? cy.width()) / 2, y: (h ?? cy.height()) / 2 };
}

function CanvasButton({
  children,
  label,
  onClick,
}: {
  children: React.ReactNode;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="flex h-7 w-7 items-center justify-center rounded-md border border-slate-200
                 bg-white text-sm text-slate-600 shadow-xs hover:bg-slate-50"
    >
      {children}
    </button>
  );
}

function Legend() {
  return (
    <div className="pointer-events-none absolute bottom-3 left-3 flex flex-wrap items-center gap-3
                    rounded-md bg-white/90 px-2.5 py-1.5 text-[11px] text-slate-600
                    ring-1 ring-slate-200 backdrop-blur">
      <LegendItem className="rounded-sm bg-slate-800">Subject</LegendItem>
      <LegendItem className="rounded-sm border border-slate-300 bg-white">Company</LegendItem>
      <LegendItem className="rounded-full border border-sky-300 bg-sky-50">Individual</LegendItem>
      <LegendItem className="rounded-sm border-2 border-red-500 bg-red-50">Sanctioned</LegendItem>
      <span className="text-slate-400">Edge width = size of holding</span>
    </div>
  );
}

function LegendItem({ className, children }: { className: string; children: React.ReactNode }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className={`h-2.5 w-3.5 ${className}`} aria-hidden />
      {children}
    </span>
  );
}

// Wide and comparatively shallow. A structure only four ranks deep would
// otherwise be scaled to fit its height and end up a narrow column in the
// middle of an empty canvas; spreading siblings horizontally fills the space
// and leaves room for the percentage labels between ranks.
const LAYOUT = {
  name: "dagre",
  rankDir: "TB",
  nodeSep: 48,
  rankSep: 64,
  edgeSep: 18,
  animate: false,
  fit: true,
  padding: 28,
} as unknown as cytoscape.LayoutOptions;

const STYLESHEET: cytoscape.StylesheetJson = [
  {
    selector: "node",
    style: {
      label: "data(label)",
      "font-size": 10,
      "font-family": "ui-sans-serif, system-ui, sans-serif",
      "text-valign": "center",
      "text-halign": "center",
      "text-wrap": "wrap",
      "text-max-width": "108px",
      width: 132,
      height: 40,
      shape: "round-rectangle",
      "background-color": "#ffffff",
      "border-width": 1,
      "border-color": "#cbd5e1",
      color: "#0f172a",
      "transition-property": "opacity, border-color, border-width",
      "transition-duration": 120,
    },
  },
  {
    selector: "node.person",
    style: {
      shape: "round-rectangle",
      "background-color": "#f0f9ff",
      "border-color": "#7dd3fc",
      width: 124,
      height: 38,
    },
  },
  {
    selector: "node.root",
    style: {
      "background-color": "#0f172a",
      "border-color": "#0f172a",
      "border-width": 2,
      color: "#ffffff",
      "font-weight": "bold",
      width: 156,
      height: 46,
    },
  },
  {
    selector: "node.sanctioned",
    style: {
      "border-color": "#dc2626",
      "border-width": 2.5,
      "background-color": "#fef2f2",
      color: "#7f1d1d",
    },
  },
  {
    selector: "node.pep",
    style: { "border-color": "#d97706", "border-width": 2, "background-color": "#fffbeb" },
  },
  {
    selector: "edge",
    style: {
      label: "data(label)",
      "font-size": 9,
      "font-family": "ui-monospace, monospace",
      color: "#475569",
      // Opaque chip behind the label so a percentage crossing a node below it
      // stays readable rather than blending into the node's fill.
      "text-background-color": "#ffffff",
      "text-background-opacity": 1,
      "text-background-padding": "3px",
      "text-background-shape": "roundrectangle",
      "text-border-width": 1,
      "text-border-color": "#e2e8f0",
      "text-border-opacity": 1,
      "curve-style": "bezier",
      "target-arrow-shape": "triangle",
      "target-arrow-color": "#94a3b8",
      "line-color": "#94a3b8",
      "arrow-scale": 0.85,
      // Thickness carries the size of the holding: a 5% stake and a 95% stake
      // should not look alike.
      width: "mapData(weight, 0, 100, 1, 5)",
      "transition-property": "opacity, line-color",
      "transition-duration": 120,
    },
  },
  { selector: ".dimmed", style: { opacity: 0.18 } },
  { selector: "node.focused", style: { "border-color": "#0284c7", "border-width": 2.5 } },
  { selector: ".trace-dim", style: { opacity: 0.14 } },
  {
    selector: "edge.trace",
    style: { "line-color": "#0284c7", "target-arrow-color": "#0284c7", "z-index": 10 },
  },
  {
    selector: "node.trace",
    style: { "border-color": "#0284c7", "border-width": 2.5, "z-index": 10 },
  },
];
