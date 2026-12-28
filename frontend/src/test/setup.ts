import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(cleanup);

// jsdom has no canvas. The mesh then draws nothing, and its maths is tested directly.
HTMLCanvasElement.prototype.getContext = () => null;
