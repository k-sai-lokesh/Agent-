/**
 * Geometry for the animated wireframe. Every movement uses a whole-number multiple of
 * `phase` (0 to 2π), so the last frame of a loop is exactly the first one.
 */
export const LOOP_SECONDS = 12;
export const TAU = Math.PI * 2;
const TILT = 0.95; // fixed viewing angle: the camera never moves

export interface Point {
  x: number;
  y: number;
}

/** A point on a rippling ring-shaped surface, projected without perspective. */
export function meshPoint(u: number, v: number, phase: number): Point {
  const tube =
    0.4 * (1 + 0.32 * Math.sin(3 * u + phase) + 0.18 * Math.sin(2 * v + 2 * u - phase));
  const ring = 1 + 0.12 * Math.sin(2 * u - phase);
  const x = (ring + tube * Math.cos(v)) * Math.cos(u);
  const depth = (ring + tube * Math.cos(v)) * Math.sin(u);
  const height = tube * Math.sin(v) + 0.2 * Math.sin(2 * u + phase);
  return { x, y: depth * Math.cos(TILT) + height * Math.sin(TILT) };
}
