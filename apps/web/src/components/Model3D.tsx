"use client";

// Display-only 3D view built from the layout data (ADR-004a). Not authoritative geometry:
// the IFC download is the model of record.
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

import { type Box, toWorld, wallBoxes } from "@/lib/house3d";
import type { Layout, Opening, Rect, Wall } from "@/lib/types";

const STOREY = 3.0;
const CUT = 1.5; // above the window sills, so doors and windows show in the cut-away
const COLOURS: Record<string, number> = {
  living: 0xe7d8c9,
  dining: 0xe9dfc4,
  kitchen: 0xd9e4cf,
  bedroom: 0xcfdbe6,
  bathroom: 0xd5e8e8,
  corridor: 0xf1efec,
  stair: 0xb8b4ae,
  terrace: 0xc9d3c9,
};

function label(text: string): THREE.Sprite {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 64;
  const g = c.getContext("2d")!;
  g.fillStyle = "rgba(255,255,255,0.85)";
  g.fillRect(0, 8, 256, 48);
  g.fillStyle = "#1c1917";
  g.font = "28px system-ui, sans-serif";
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.fillText(text, 128, 32);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false }));
  sprite.scale.set(2.4, 0.6, 1);
  return sprite;
}

/** level: a floor index shows that floor alone with cut-away walls; "all" stacks every floor. */
type Props = { layout: Layout; walls: Wall[]; openings: Opening[]; level?: number | "all" };

export default function Model3D({ layout, walls, openings, level = "all" }: Props) {
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const width = el.clientWidth;
    const height = 420;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xf5f5f4);
    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 500);
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(window.devicePixelRatio);
    el.appendChild(renderer.domElement);
    scene.add(new THREE.AmbientLight(0xffffff, 0.7));
    const sun = new THREE.DirectionalLight(0xffffff, 0.8);
    sun.position.set(20, 40, 25);
    scene.add(sun);

    // All positions go through toWorld, so the view has the same left and right as the plan.
    const plot = layout.plot;
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(plot.w, plot.d), new THREE.MeshLambertMaterial({ color: 0xdde5d5 }));
    ground.rotation.x = -Math.PI / 2;
    ground.position.set(...toWorld(plot.w / 2, plot.d / 2, -0.04));
    scene.add(ground);

    const wallMat = new THREE.MeshLambertMaterial({ color: 0xffffff });
    const glassMat = new THREE.MeshLambertMaterial({ color: 0x8fc3e0, transparent: true, opacity: 0.6 });
    const addBox = (b: Box, y0: number, material: THREE.Material) => {
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(b.w, b.z1 - b.z0, b.d), material);
      mesh.position.set(...toWorld(b.x, b.y, y0 + (b.z0 + b.z1) / 2));
      scene.add(mesh);
    };
    const addFloor = (r: Rect | null, kind: string, y0: number) => {
      if (!r) return;
      const material = new THREE.MeshLambertMaterial({ color: COLOURS[kind] ?? 0xeeeeee });
      addBox({ x: r.x + r.w / 2, y: r.y + r.d / 2, w: r.w, d: r.d, z0: -0.025, z1: 0.025 }, y0, material);
    };
    const addLabel = (r: Rect | null, text: string, height: number) => {
      if (!r) return;
      const tag = label(text);
      tag.position.set(...toWorld(r.x + r.w / 2, r.y + r.d / 2, height));
      scene.add(tag);
    };
    const top = level === "all" ? layout.floors.length - 1 : level;
    const shown = level === "all" ? layout.floors : layout.floors.filter((f) => f.level === level);
    for (const floor of shown) {
      const y0 = floor.level * STOREY;
      for (const r of floor.rooms) addFloor(r.rect, r.type, y0);
      addFloor(floor.corridor, "corridor", y0);
      addFloor(floor.stair, "stair", y0);
      addFloor(floor.terrace, "terrace", y0);
      addLabel(floor.terrace, "Terrace", y0 + 1);
      if (floor.level === top) {
        for (const r of floor.rooms) addLabel(r.rect, r.name, y0 + 1.8);
        addLabel(floor.stair, "Stairs", y0 + 1.8);
      }
      // Cut-away walls on the floor being looked at, full height below it.
      const height = floor.level === top ? CUT : STOREY;
      for (const wall of walls.filter((w) => w.floor === floor.level)) {
        const { solid, glass } = wallBoxes(wall, openings, height);
        for (const b of solid) addBox(b, y0, wallMat);
        for (const b of glass) addBox(b, y0, glassMat);
      }
    }

    const fp = layout.floors[0].footprint;
    const centreY = level === "all" ? (layout.floors.length * STOREY) / 2 : level * STOREY;
    const centre = new THREE.Vector3(...toWorld(fp.x + fp.w / 2, fp.y + fp.d / 2, centreY));
    const dist = Math.max(fp.w, fp.d) * 1.3 + 4; // frame the building, not the whole plot
    camera.position.set(centre.x + dist * 0.5, centre.y + dist, centre.z + dist * 0.8); // from the road side
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.copy(centre);
    controls.update();

    let frame = 0;
    const tick = () => {
      frame = requestAnimationFrame(tick);
      controls.update();
      renderer.render(scene, camera);
    };
    tick();
    return () => {
      cancelAnimationFrame(frame);
      controls.dispose();
      renderer.dispose();
      scene.traverse((o) => {
        if (o instanceof THREE.Mesh) {
          o.geometry.dispose();
          (o.material as THREE.Material).dispose();
        } else if (o instanceof THREE.Sprite) {
          o.material.map?.dispose();
          o.material.dispose();
        }
      });
      el.removeChild(renderer.domElement);
    };
  }, [layout, walls, openings, level]);

  return (
    <div>
      <div ref={host} className="w-full overflow-hidden rounded-md border border-stone-200" />
      <p className="mt-1 text-xs text-stone-500">Display only, drag to orbit. The IFC file is the model of record.</p>
    </div>
  );
}
