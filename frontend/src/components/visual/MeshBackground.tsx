import { useEffect, useRef } from "react";
import { drawMesh } from "./drawMesh";
import { IDLE_MS, LOOP_SECONDS, MAX_TILT, TAU, damp, normalizePointer } from "./mesh";

interface Placement {
  x: number;
  y: number;
  scale: number;
  opacity: number;
}

/**
 * Where the mesh rests. A page reserves a spot with `data-mesh-anchor`; the value is the
 * opacity there. Without one (sign-in pages), or once scrolled away, it rests faintly.
 */
function restingPlace(width: number, height: number): Placement {
  const away = {
    x: width * 0.74,
    y: height * 0.55,
    scale: Math.min(width / 4, height / 2.8),
    opacity: 0.28,
  };
  const anchor = document.querySelector<HTMLElement>("[data-mesh-anchor]");
  const box = anchor?.getBoundingClientRect();
  if (!anchor || !box || box.height === 0) return away;

  const shown = Math.max(0, Math.min(box.bottom, height) - Math.max(box.top, 0));
  const t = Math.min(1, shown / Math.min(box.height, height));
  const mix = (from: number, to: number) => from + (to - from) * t;
  const size = Number(anchor.dataset.meshSize ?? 1);
  return {
    x: mix(away.x, box.left + box.width / 2),
    y: mix(away.y, box.top + box.height / 2),
    scale: mix(away.scale, Math.min(box.width / 3.4, box.height / 2.3) * size),
    opacity: mix(away.opacity, Number(anchor.dataset.meshAnchor || 1)),
  };
}

/**
 * One full-page canvas behind every route. It lives outside <Routes>, so changing page
 * keeps its rotation and momentum. It never receives clicks.
 */
export default function MeshBackground() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const media = (query: string) => window.matchMedia?.(query).matches ?? false;
    const still = media("(prefers-reduced-motion: reduce)");
    const hasCursor = media("(hover: hover) and (pointer: fine)");

    // Raw input, written by events and read by the animation loop.
    const pointer = { x: 0, y: 0, inside: false, movedAt: 0 };
    // Smoothed values that are actually drawn.
    const eased = { x: 0, y: 0, presence: 0 };
    let place: Placement | null = null;
    let lastScroll = window.scrollY;
    let width = 0;
    let height = 0;
    let time = 0;
    let trail = 0;
    let previous = 0;
    let drawn = "";
    let frame = 0;

    const resize = () => {
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      canvas.width = width * ratio;
      canvas.height = height * ratio;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      drawn = "";
    };

    const onMove = (event: PointerEvent) => {
      if (event.pointerType === "touch") return;
      Object.assign(pointer, normalizePointer(event.clientX, event.clientY, width, height));
      pointer.inside = true;
      pointer.movedAt = performance.now();
    };
    const onLeave = () => {
      pointer.inside = false;
    };

    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      const seconds = Math.min(0.1, previous ? (now - previous) / 1000 : 1 / 60);
      previous = now;

      const active = pointer.inside && now - pointer.movedAt < IDLE_MS;
      eased.x = damp(eased.x, active ? pointer.x : 0, seconds);
      eased.y = damp(eased.y, active ? pointer.y : 0, seconds);
      eased.presence = damp(eased.presence, active ? 1 : 0, seconds, 0.05);

      const target = restingPlace(width, height);
      if (!place || still) {
        place = target;
      } else {
        // Follow scrolling exactly; glide only when the page itself changes.
        place.y -= window.scrollY - lastScroll;
        place.x = damp(place.x, target.x, seconds);
        place.y = damp(place.y, target.y, seconds);
        place.scale = damp(place.scale, target.scale, seconds);
        place.opacity = damp(place.opacity, target.opacity, seconds);
      }
      lastScroll = window.scrollY;

      const dark = document.documentElement.classList.contains("dark");
      if (still) {
        // Nothing animates; redraw only if the page, size or theme changed.
        const next = `${width},${height},${place.x},${place.y},${place.scale},${place.opacity},${dark}`;
        if (next === drawn) return;
        drawn = next;
      } else {
        time = (time + seconds) % LOOP_SECONDS;
        trail = (trail + seconds * eased.presence * 45) % 240;
      }

      const phase = (time / LOOP_SECONDS) * TAU;
      drawMesh(ctx, {
        width,
        height,
        phase,
        // Drift a little toward the cursor, never far enough to leave its spot.
        x: place.x + eased.x * Math.min(56, width * 0.04),
        y: place.y + eased.y * Math.min(36, height * 0.04),
        scale: place.scale,
        opacity: place.opacity,
        pointerX: eased.x,
        pointerY: eased.y,
        presence: eased.presence,
        yaw: 0.1 * Math.sin(phase) + eased.x * MAX_TILT, // slow sway plus cursor
        pitch: eased.y * MAX_TILT,
        trail,
        dark,
      });
    };

    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    resize();
    if (hasCursor && !still) {
      window.addEventListener("pointermove", onMove, { passive: true });
      document.documentElement.addEventListener("pointerleave", onLeave);
      window.addEventListener("blur", onLeave);
    }
    frame = requestAnimationFrame(tick);

    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener("pointermove", onMove);
      document.documentElement.removeEventListener("pointerleave", onLeave);
      window.removeEventListener("blur", onLeave);
    };
  }, []);

  return (
    <canvas
      ref={ref}
      aria-hidden="true"
      data-testid="mesh-background"
      className="pointer-events-none fixed inset-0 z-0 h-full w-full"
    />
  );
}
