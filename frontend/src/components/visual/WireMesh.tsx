import { useEffect, useRef } from "react";
import { LOOP_SECONDS, TAU, meshPoint } from "./mesh";

const FRAME_MS = 1000 / 30; // 30 frames a second is smooth here and saves battery

function draw(ctx: CanvasRenderingContext2D, width: number, height: number, phase: number) {
  ctx.clearRect(0, 0, width, height);
  const scale = Math.min(width / 3.4, height / 2.3);
  const at = (u: number, v: number) => {
    const p = meshPoint(u, v, phase);
    return [width / 2 + p.x * scale, height / 2 + p.y * scale] as const;
  };
  const line = (count: number, point: (t: number) => readonly [number, number]) => {
    ctx.beginPath();
    for (let i = 0; i <= count; i++) {
      const [x, y] = point((i / count) * TAU);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  };

  // Faint grid curves behind the mesh, pulsing softly.
  ctx.globalCompositeOperation = "source-over";
  ctx.lineWidth = 1;
  ctx.setLineDash([]);
  ctx.strokeStyle = `rgba(56, 110, 255, ${0.1 + 0.05 * Math.sin(phase)})`;
  for (let row = 1; row < 10; row++) {
    line(60, (t) => [
      (t / TAU) * width,
      (row / 10) * height + Math.sin(t * 2 + row * 0.6 + phase) * height * 0.04,
    ]);
  }

  // The wireframe. "lighter" makes crossing lines glow.
  ctx.globalCompositeOperation = "lighter";
  ctx.lineWidth = 0.8;
  ctx.strokeStyle = "rgba(34, 150, 255, 0.28)";
  for (let i = 0; i < 20; i++) line(110, (u) => at(u, (i / 20) * TAU));
  ctx.strokeStyle = "rgba(34, 211, 238, 0.18)";
  for (let i = 0; i < 56; i++) line(24, (v) => at((i / 56) * TAU, v));

  // Energy ribbons: bright dashes that flow along the contours.
  ctx.lineWidth = 2;
  ctx.setLineDash([90, 150]);
  [0, 5, 9, 14].forEach((ribbon, index) => {
    ctx.lineDashOffset = -(phase / TAU) * 240 * (index + 1);
    ctx.strokeStyle = "rgba(103, 232, 249, 0.75)";
    line(140, (u) => at(u, (ribbon / 20) * TAU));
  });
  ctx.setLineDash([]);

  // Particles drifting across the surface, one lap per loop.
  ctx.fillStyle = "rgba(207, 250, 254, 0.85)";
  for (let i = 0; i < 70; i++) {
    const [x, y] = at(i * 2.399 + phase, i * 1.117 + phase);
    ctx.beginPath();
    ctx.arc(x, y, 0.8 + (i % 3) * 0.5, 0, TAU);
    ctx.fill();
  }
}

export default function WireMesh({ className = "" }: { className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    let width = 0;
    let height = 0;
    let frame = 0;
    let last = 0;

    const resize = () => {
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      canvas.width = width * ratio;
      canvas.height = height * ratio;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      draw(ctx, width, height, 0);
    };
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      if (now - last < FRAME_MS) return;
      last = now;
      draw(ctx, width, height, (((now / 1000) % LOOP_SECONDS) / LOOP_SECONDS) * TAU);
    };

    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    resize();
    if (!still) frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, []);

  return <canvas ref={ref} aria-hidden="true" className={`block h-full w-full ${className}`} />;
}
