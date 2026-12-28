import { describe, expect, it } from "vitest";
import { MAX_TILT, TAU, damp, meshPoint, normalizePointer, projector } from "./mesh";

const samples = [0, 1.3, 2.9, 4.4];

describe("mesh animation", () => {
  it("ends each loop exactly where it started", () => {
    for (const u of samples) {
      for (const v of samples) {
        const start = meshPoint(u, v, 0);
        const end = meshPoint(u, v, TAU);
        expect(end.x).toBeCloseTo(start.x, 10);
        expect(end.y).toBeCloseTo(start.y, 10);
        expect(end.z).toBeCloseTo(start.z, 10);
      }
    }
  });

  it("actually moves during the loop", () => {
    expect(meshPoint(1, 1, 0)).not.toEqual(meshPoint(1, 1, TAU / 3));
  });
});

describe("cursor response", () => {
  it("turns the near side toward the cursor", () => {
    const near = { x: 0, y: -1, z: 1 };
    expect(projector(MAX_TILT, 0)(near).x).toBeGreaterThan(projector(0, 0)(near).x);
    expect(projector(0, MAX_TILT)(near).y).toBeGreaterThan(projector(0, 0)(near).y);
  });

  it("eases the same amount at 30 and 60 frames a second", () => {
    const twoFast = damp(damp(0, 1, 1 / 60), 1, 1 / 60);
    expect(damp(0, 1, 1 / 30)).toBeCloseTo(twoFast, 10);
  });

  it("approaches the cursor gradually and never overshoots", () => {
    let value = 0;
    for (let frame = 0; frame < 300; frame++) {
      const next = damp(value, 1, 1 / 60);
      expect(next).toBeGreaterThanOrEqual(value);
      expect(next).toBeLessThanOrEqual(1);
      value = next;
    }
    expect(damp(0, 1, 1 / 60)).toBeLessThan(0.1);
  });

  it("maps the viewport to -1..1", () => {
    expect(normalizePointer(0, 0, 800, 600)).toEqual({ x: -1, y: -1 });
    expect(normalizePointer(400, 300, 800, 600)).toEqual({ x: 0, y: 0 });
    expect(normalizePointer(2000, 600, 800, 600)).toEqual({ x: 1, y: 1 });
  });
});
