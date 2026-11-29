/**
 * The top-down stage diagram: the floor seen from above with the house at the bottom, a dot per character,
 * dashed arrows for crosses and labelled boxes for set pieces. Positions are percentages (x across from the
 * house's left, y from upstage down), so the picture scales to any size.
 */
import { useRef, useState, type PointerEvent } from "react";
import type { StageArrow, StageCharacter, StageMark, StagePiece } from "./api";

const W = 200;
const FLOOR = 104;
const H = FLOOR + 16;
const sx = (p: number) => (p / 100) * W;
const sy = (p: number) => (p / 100) * FLOOR;

/** Dot colours by script order. Dark enough for white initials on top. */
const COLORS = ["#6d3b8e", "#1f6f78", "#b0532c", "#3c5a99", "#7a6a1f", "#9b2f5f", "#2f6b3a", "#5b4a8a", "#8a5a12", "#3d6470", "#a3412f", "#4d5f2a"];
export const charColor = (c: { order: number }) => COLORS[c.order % COLORS.length]!;

/** Three letters for the dot: HER for Hermia, unique within the show. */
export function shortNames(chars: StageCharacter[]): Map<string, string> {
  const out = new Map<string, string>();
  const used = new Set<string>();
  for (const c of chars) {
    const letters = c.name.replace(/[^A-Za-z]/g, "").toUpperCase() || "X";
    let tag = letters.slice(0, 3);
    for (let i = 3; used.has(tag) && i < letters.length; i++) tag = letters.slice(0, 2) + letters[i];
    for (let n = 2; used.has(tag); n++) tag = letters.slice(0, 2) + n;
    used.add(tag);
    out.set(c.charId, tag);
  }
  return out;
}

const AREAS: [string, number, number][] = [
  ["USR", 16.7, 8],
  ["USC", 50, 8],
  ["USL", 83.3, 8],
  ["DSR", 16.7, 96],
  ["DSC", 50, 96],
  ["DSL", 83.3, 96],
];

export interface StagePicture {
  marks: StageMark[];
  arrows: StageArrow[];
  pieces: StagePiece[];
}

export function Stage(props: {
  picture: StagePicture;
  characters: StageCharacter[];
  /** Larger labels and the stage areas; for the enlarged view and the editor. */
  big?: boolean;
  /** Drag dots and set pieces around. */
  onChange?: (picture: StagePicture) => void;
  label?: string;
}) {
  const { picture, big } = props;
  const svg = useRef<SVGSVGElement>(null);
  const [drag, setDrag] = useState<{ kind: "mark" | "piece"; index: number; dx: number; dy: number }>();
  const byId = new Map(props.characters.map((c) => [c.charId, c]));
  const names = shortNames(props.characters);
  const r = big ? 6.5 : 10;
  const id = useRef(`ah${Math.random().toString(36).slice(2, 8)}`).current;

  const point = (e: PointerEvent) => {
    const el = svg.current;
    const m = el?.getScreenCTM();
    if (!el || !m) return { x: 0, y: 0 };
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse());
    return { x: (p.x / W) * 100, y: (p.y / FLOOR) * 100 };
  };
  const clamp = (v: number) => Math.round(Math.min(100, Math.max(0, v)) * 10) / 10;

  const start = (kind: "mark" | "piece", index: number) => (e: PointerEvent) => {
    if (!props.onChange) return;
    e.preventDefault();
    (e.target as Element).setPointerCapture?.(e.pointerId);
    const p = point(e);
    const at = kind === "mark" ? picture.marks[index]! : picture.pieces[index]!;
    setDrag({ kind, index, dx: p.x - at.x, dy: p.y - at.y });
  };
  const move = (e: PointerEvent) => {
    if (!drag || !props.onChange) return;
    const p = point(e);
    if (drag.kind === "mark") {
      const marks = picture.marks.map((m, i) => (i === drag.index ? { ...m, x: clamp(p.x - drag.dx), y: clamp(p.y - drag.dy) } : m));
      props.onChange({ ...picture, marks });
    } else {
      const pieces = picture.pieces.map((m, i) =>
        i === drag.index ? { ...m, x: clamp(Math.min(p.x - drag.dx, 100 - m.w)), y: clamp(Math.min(p.y - drag.dy, 100 - m.h)) } : m,
      );
      props.onChange({ ...picture, pieces });
    }
  };
  const end = () => setDrag(undefined);
  const editable = Boolean(props.onChange);

  return (
    <svg
      ref={svg}
      viewBox={`0 0 ${W} ${H}`}
      className={`bk-stage${editable ? " bk-stage-edit" : ""}`}
      role="img"
      aria-label={props.label ?? "Stage diagram"}
      onPointerMove={move}
      onPointerUp={end}
      onPointerCancel={end}
    >
      <defs>
        <marker id={id} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5" markerHeight="5" orient="auto">
          <path d="M0 0 L8 4 L0 8 z" fill="var(--ink-2)" />
        </marker>
      </defs>
      <rect x="0" y="0" width={W} height={FLOOR} fill="var(--bk-floor)" />
      <rect x="0" y={FLOOR} width={W} height={H - FLOOR} fill="var(--sand)" />
      {[1, 2].map((i) => (
        <g key={i} stroke="var(--bk-floor-line)" strokeDasharray="2 3">
          <line x1={(W * i) / 3} y1="0" x2={(W * i) / 3} y2={FLOOR} />
          <line x1="0" y1={(FLOOR * i) / 3} x2={W} y2={(FLOOR * i) / 3} />
        </g>
      ))}
      {big &&
        AREAS.map(([t, x, y]) => (
          <text key={t} x={sx(x)} y={sy(y)} textAnchor="middle" className="bk-area">
            {t}
          </text>
        ))}
      <text x={W / 2} y={H - 4.5} textAnchor="middle" className="bk-house">
        HOUSE
      </text>
      {picture.pieces.map((p, i) => (
        <g key={`p${i}`} onPointerDown={start("piece", i)} className={editable ? "bk-grab" : undefined}>
          <rect x={sx(p.x)} y={sy(p.y)} width={sx(p.w)} height={sy(p.h)} rx="3" fill="var(--sand)" stroke="var(--bk-floor-line)" />
          {(big || editable) && (
            <text x={sx(p.x + p.w / 2)} y={sy(p.y + p.h / 2) + 2} textAnchor="middle" className="bk-piece">
              {p.label}
            </text>
          )}
        </g>
      ))}
      {picture.arrows.map((a, i) => (
        <line
          key={`a${i}`}
          x1={sx(a.x1)}
          y1={sy(a.y1)}
          x2={sx(a.x2)}
          y2={sy(a.y2)}
          stroke="var(--ink-2)"
          strokeWidth="1.2"
          strokeDasharray="3 2"
          markerEnd={`url(#${id})`}
        />
      ))}
      {picture.marks.map((m, i) => {
        const c = byId.get(m.charId);
        if (!c) return null;
        return (
          <g key={m.charId} onPointerDown={start("mark", i)} className={editable ? "bk-grab" : undefined}>
            <title>{c.name}</title>
            {c.mine && <circle cx={sx(m.x)} cy={sy(m.y)} r={r + 3.5} fill="none" stroke="var(--ink)" strokeWidth="1.5" />}
            <circle cx={sx(m.x)} cy={sy(m.y)} r={r} fill={charColor(c)} />
            <text x={sx(m.x)} y={sy(m.y) + (big ? 2 : 3)} textAnchor="middle" className={big ? "bk-dot" : "bk-dot bk-dot-sm"}>
              {names.get(m.charId)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/** Crosses from the last beat's marks to this one's, for every character who moved. */
export function autoArrows(prev: StageMark[], marks: StageMark[]): StageArrow[] {
  const before = new Map(prev.map((m) => [m.charId, m]));
  const arrows: StageArrow[] = [];
  for (const m of marks) {
    const p = before.get(m.charId);
    if (!p || Math.hypot(p.x - m.x, p.y - m.y) < 4) continue;
    // Stop short of the dot so the arrowhead shows.
    const d = Math.hypot(m.x - p.x, m.y - p.y);
    const k = Math.max(0, (d - 4) / d);
    arrows.push({ charId: m.charId, x1: p.x, y1: p.y, x2: Math.round((p.x + (m.x - p.x) * k) * 10) / 10, y2: Math.round((p.y + (m.y - p.y) * k) * 10) / 10 });
  }
  return arrows;
}
