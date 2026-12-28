/**
 * Pure maths for the animated wireframe. Ambient movement uses whole-number multiples of
 * `phase` (0 to 2π), so the last frame of a loop is exactly the first one.
 */
export const LOOP_SECONDS = 12;
export const TAU = Math.PI * 2;
export const BASE_PITCH = 0.95; // resting viewing angle
export const MAX_TILT = (18 * Math.PI) / 180; // how far it turns toward the cursor
export const IDLE_MS = 4000;

export interface Point3 {
  x: number;
  y: number;
  z: number;
}

export interface Projected {
  x: number;
  y: number;
  /** Positive is nearer to the viewer. */
  depth: number;
}

/** A point on a rippling ring-shaped surface. `thickness` shrinks it to make an inner core. */
export function meshPoint(u: number, v: number, phase: number, thickness = 1): Point3 {
  const tube =
    thickness *
    0.4 *
    (1 + 0.32 * Math.sin(3 * u + phase) + 0.18 * Math.sin(2 * v + 2 * u - phase));
  const ring = 1 + 0.12 * Math.sin(2 * u - phase);
  return {
    x: (ring + tube * Math.cos(v)) * Math.cos(u),
    y: tube * Math.sin(v) + 0.2 * Math.sin(2 * u + phase),
    z: (ring + tube * Math.cos(v)) * Math.sin(u),
  };
}

/** Returns a function that views a point from the resting angle, then turns it. */
export function projector(yaw: number, pitch: number): (p: Point3) => Projected {
  const [sb, cb] = [Math.sin(BASE_PITCH), Math.cos(BASE_PITCH)];
  const [sy, cy] = [Math.sin(yaw), Math.cos(yaw)];
  const [sp, cp] = [Math.sin(pitch), Math.cos(pitch)];
  return (p) => {
    const down = p.z * cb + p.y * sb;
    const near = p.z * sb - p.y * cb;
    const x = p.x * cy + near * sy;
    const turned = -p.x * sy + near * cy;
    const y = down * cp + turned * sp;
    const depth = -down * sp + turned * cp;
    const perspective = 1 / (1 - depth * 0.09);
    return { x: x * perspective, y: y * perspective, depth };
  };
}

/** Move toward a target by the same amount per second at any frame rate. */
export function damp(current: number, target: number, seconds: number, ease = 0.065): number {
  return current + (target - current) * (1 - Math.pow(1 - ease, seconds * 60));
}

/** Screen position as -1 to +1 from the middle of the viewport. */
export function normalizePointer(x: number, y: number, width: number, height: number) {
  const clamp = (value: number) => Math.max(-1, Math.min(1, value));
  return { x: clamp((x / width) * 2 - 1), y: clamp((y / height) * 2 - 1) };
}
