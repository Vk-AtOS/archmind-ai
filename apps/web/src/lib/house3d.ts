// Geometry for the 3D house view, kept apart from three.js so it can be tested without a browser.
import type { Opening, Wall } from "./types";

export const DOOR_H = 2.1;
export const SILL = 0.9;
export const HEAD = 2.1;

/**
 * Layout x (left to right, seen from the road), y (away from the road) and height, as three.js x, y, z.
 * The minus sign matters: without it the house is a mirror image of the plan (ARCH-178).
 */
export const toWorld = (x: number, y: number, h: number): [number, number, number] => [x, h, -y];

/** A box in layout coordinates: centre and size in plan, plus its bottom and top. */
export type Box = { x: number; y: number; w: number; d: number; z0: number; z1: number };

/** A wall as solid boxes up to `height`, with gaps for its doors and windows, plus the panes that fit in them. */
export function wallBoxes(wall: Wall, openings: Opening[], height: number): { solid: Box[]; glass: Box[] } {
  const along = wall.y1 === wall.y2; // runs along x
  const line = along ? wall.y1 : wall.x1;
  const [start, end] = along ? [wall.x1, wall.x2] : [wall.y1, wall.y2];
  const thick = wall.thickness;
  const box = (a: number, b: number, z0: number, z1: number, t = thick): Box =>
    along ? { x: (a + b) / 2, y: line, w: b - a, d: t, z0, z1 } : { x: line, y: (a + b) / 2, w: t, d: b - a, z0, z1 };
  const mine = openings
    .filter((o) => o.floor === wall.floor && o.horizontal === along && Math.abs((along ? o.y : o.x) - line) < 0.006)
    .map((o) => ({ kind: o.kind, at: along ? o.x : o.y, half: o.width / 2 }))
    .filter((o) => o.at > start && o.at < end)
    .sort((p, q) => p.at - q.at);
  const solid: Box[] = [];
  const glass: Box[] = [];
  const add = (a: number, b: number, z0: number, z1: number) => {
    if (b - a > 1e-6 && Math.min(z1, height) - z0 > 1e-6) solid.push(box(a, b, z0, Math.min(z1, height)));
  };
  // Half a thickness past each end, so corners meet; a wall end that meets nothing is only slightly long.
  let u = start - thick / 2;
  for (const o of mine) {
    const a = o.at - o.half;
    const b = o.at + o.half;
    add(u, a, 0, height);
    if (o.kind === "window") {
      add(a, b, 0, SILL);
      add(a, b, HEAD, height);
      if (height > SILL) glass.push(box(a, b, SILL, Math.min(HEAD, height), 0.03));
    } else add(a, b, DOOR_H, height);
    u = b;
  }
  add(u, end + thick / 2, 0, height);
  return { solid, glass };
}
