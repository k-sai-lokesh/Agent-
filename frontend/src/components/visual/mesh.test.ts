import { describe, expect, it } from "vitest";
import { TAU, meshPoint } from "./mesh";

describe("mesh animation", () => {
  const samples = [0, 1.3, 2.9, 4.4];

  it("ends each loop exactly where it started", () => {
    for (const u of samples) {
      for (const v of samples) {
        const start = meshPoint(u, v, 0);
        const end = meshPoint(u, v, TAU);
        expect(end.x).toBeCloseTo(start.x, 10);
        expect(end.y).toBeCloseTo(start.y, 10);
      }
    }
  });

  it("actually moves during the loop", () => {
    expect(meshPoint(1, 1, 0)).not.toEqual(meshPoint(1, 1, TAU / 3));
  });
});
