import { expect, test } from "@playwright/test";
import * as THREE from "three";

import { toWorld, wallBoxes } from "../src/lib/house3d";

// ARCH-178: the 3D house was a mirror image of the plan. No browser needed.
test("seen from the road, the plan's left is on the left", () => {
  const road = new THREE.Vector3(...toWorld(4.5, -12, 12));
  const house = new THREE.Vector3(...toWorld(4.5, 6, 0));
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 200);
  camera.position.copy(road);
  camera.lookAt(house);
  camera.updateMatrixWorld();
  const screen = (x: number, y: number) => new THREE.Vector3(...toWorld(x, y, 0)).project(camera);
  expect(screen(1, 4).x).toBeLessThan(screen(8, 4).x);
  expect(screen(4.5, 1).y).toBeLessThan(screen(4.5, 8).y); // the road side is nearer, so lower on screen
});

// ARCH-179: walls leave gaps for doors and windows.
test("a wall has gaps where its door and window are", () => {
  const wall = { floor: 0, x1: 0, y1: 2, x2: 6, y2: 2, thickness: 0.2 };
  const at = { floor: 0, y: 2, horizontal: true };
  const openings = [
    { ...at, kind: "window" as const, x: 4, width: 1.2 },
    { ...at, kind: "door" as const, x: 1, width: 1 },
    { ...at, floor: 1, kind: "door" as const, x: 2.5, width: 1 }, // another floor
    { ...at, y: 5, kind: "door" as const, x: 2.5, width: 1 }, // another wall
  ];
  const { solid, glass } = wallBoxes(wall, openings, 3);
  const hit = (x: number, z: number) =>
    solid.some((b) => Math.abs(x - b.x) < b.w / 2 && z > b.z0 && z < b.z1);
  expect([hit(1, 1), hit(1, 2.5)]).toEqual([false, true]); // through the door, then above it
  expect([hit(4, 0.5), hit(4, 1.5), hit(4, 2.5)]).toEqual([true, false, true]); // below, through and above the window
  expect(hit(2.5, 1)).toBe(true);
  expect(glass).toEqual([expect.objectContaining({ x: 4, y: 2, z0: 0.9, z1: 2.1 })]);
  for (const b of wallBoxes(wall, openings, 1.2).solid) expect(b.z1).toBeLessThanOrEqual(1.2); // cut-away view

  const side = wallBoxes({ ...wall, x1: 3, y1: 0, x2: 3, y2: 4 }, [], 3).solid[0]; // runs away from the road
  expect([side.x, side.w]).toEqual([3, 0.2]);
  expect(side.y).toBeCloseTo(2);
  expect(side.d).toBeCloseTo(4.2);
});
