import { TAU, meshPoint, projector } from "./mesh";

export interface Scene {
  width: number;
  height: number;
  phase: number;
  /** Centre and size of the mesh, in screen pixels. */
  x: number;
  y: number;
  scale: number;
  opacity: number;
  /** Cursor position from -1 to +1, already smoothed. */
  pointerX: number;
  pointerY: number;
  /** 0 when idle, 1 while the cursor is moving. */
  presence: number;
  yaw: number;
  pitch: number;
  /** Extra distance the light trails have travelled because of the cursor. */
  trail: number;
  dark: boolean;
}

const palettes = {
  dark: {
    blend: "lighter" as GlobalCompositeOperation,
    grid: "56, 110, 255",
    core: "rgba(99, 102, 241, 0.16)",
    ring: "rgba(34, 150, 255, 0.27)",
    rib: "rgba(34, 211, 238, 0.17)",
    ribbon: "rgba(103, 232, 249, 0.75)",
    node: "207, 250, 254",
    glow: "34, 211, 238",
  },
  // On white, additive light disappears, so use darker inks and normal blending.
  light: {
    blend: "source-over" as GlobalCompositeOperation,
    grid: "37, 99, 235",
    core: "rgba(79, 70, 229, 0.16)",
    ring: "rgba(29, 78, 216, 0.26)",
    rib: "rgba(14, 116, 144, 0.2)",
    ribbon: "rgba(8, 145, 178, 0.8)",
    node: "30, 64, 175",
    glow: "8, 145, 178",
  },
};

export function drawMesh(ctx: CanvasRenderingContext2D, scene: Scene): void {
  const { width, height, phase, scale, presence } = scene;
  const colors = palettes[scene.dark ? "dark" : "light"];
  const cursorX = ((scene.pointerX + 1) / 2) * width;
  const cursorY = ((scene.pointerY + 1) / 2) * height;
  const reach = scale * 0.65;
  const nearness = (x: number, y: number) =>
    presence * Math.exp(-((x - cursorX) ** 2 + (y - cursorY) ** 2) / (reach * reach));

  /** One depth layer. Larger `depth` reacts more strongly to the cursor. */
  const layer = (depth: number, thickness: number, ripple: boolean) => {
    const project = projector(scene.yaw * depth, scene.pitch * depth);
    const shiftX = scene.pointerX * presence * (depth - 1) * 36;
    const shiftY = scene.pointerY * presence * (depth - 1) * 24;
    return (u: number, v: number) => {
      const p = project(meshPoint(u, v, phase, thickness));
      let x = scene.x + shiftX + p.x * scale;
      let y = scene.y + shiftY + p.y * scale;
      const boost = ripple ? nearness(x, y) : 0;
      if (boost > 0.02) {
        const dx = x - cursorX;
        const dy = y - cursorY;
        const distance = Math.hypot(dx, dy) || 1;
        const wave = Math.sin(distance * 0.07 - phase * 14) * boost * 7;
        x += (dx / distance) * wave;
        y += (dy / distance) * wave;
      }
      return { x, y, boost };
    };
  };

  const line = (count: number, point: (t: number) => { x: number; y: number }) => {
    ctx.beginPath();
    for (let i = 0; i <= count; i++) {
      const { x, y } = point((i / count) * TAU);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  };

  ctx.clearRect(0, 0, width, height);
  ctx.save();
  ctx.globalAlpha = scene.opacity;

  // Faint outer trails across the whole page. They move least.
  ctx.lineWidth = 1;
  ctx.strokeStyle = `rgba(${colors.grid}, ${0.08 + 0.04 * Math.sin(phase)})`;
  const driftX = scene.pointerX * presence * 10;
  const driftY = scene.pointerY * presence * 8;
  for (let row = 1; row < 10; row++) {
    line(70, (t) => ({
      x: (t / TAU) * (width + 40) - 20 + driftX,
      y: (row / 10) * height + Math.sin(t * 2 + row * 0.6 + phase) * height * 0.03 + driftY,
    }));
  }

  ctx.globalCompositeOperation = colors.blend;

  // Inner core.
  const core = layer(0.6, 0.45, false);
  ctx.strokeStyle = colors.core;
  for (let i = 0; i < 8; i++) line(80, (u) => core(u, (i / 8) * TAU));

  // Surface wireframe.
  const surface = layer(1, 1, true);
  ctx.lineWidth = 0.8;
  ctx.strokeStyle = colors.ring;
  for (let i = 0; i < 20; i++) line(100, (u) => surface(u, (i / 20) * TAU));
  ctx.strokeStyle = colors.rib;
  for (let i = 0; i < 52; i++) line(24, (v) => surface((i / 52) * TAU, v));

  // Energy trails.
  const trails = layer(1.12, 1.04, true);
  ctx.lineWidth = 2;
  ctx.strokeStyle = colors.ribbon;
  ctx.setLineDash([90, 150]);
  [0, 5, 9, 14].forEach((ribbon, index) => {
    ctx.lineDashOffset = -((phase / TAU) * 240 + scene.trail) * (index + 1);
    line(130, (u) => trails(u, (ribbon / 20) * TAU));
  });
  ctx.setLineDash([]);

  // Surface nodes. They move most, and brighten near the cursor.
  const nodes = layer(1.28, 1.08, true);
  for (let i = 0; i < 80; i++) {
    const { x, y, boost } = nodes(i * 2.399 + phase, i * 1.117 + phase);
    const radius = 0.8 + (i % 3) * 0.5;
    if (boost > 0.08) {
      ctx.fillStyle = `rgba(${colors.glow}, ${boost * 0.3})`;
      ctx.beginPath();
      ctx.arc(x, y, radius * 4.5, 0, TAU);
      ctx.fill();
    }
    ctx.fillStyle = `rgba(${colors.node}, ${0.75 + boost * 0.25})`;
    ctx.beginPath();
    ctx.arc(x, y, radius + boost * 1.6, 0, TAU);
    ctx.fill();
  }
  ctx.restore();
}
