import { afterEach, describe, expect, it, vi } from "vitest";
import { askQuestion } from "./agents";
import { errorMessage } from "./api";

const request = { dataset_id: "d1", sheet: 0, question: "trend", use_gemini: false };

/** A response that arrives in the given pieces, however they cut the events. */
function reply(pieces: string[], status = 200) {
  const body = new ReadableStream({
    start(controller) {
      for (const piece of pieces) controller.enqueue(new TextEncoder().encode(piece));
      controller.close();
    },
  });
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body, { status })));
}

afterEach(() => vi.unstubAllGlobals());

describe("live run", () => {
  it("passes on progress as it arrives and returns the saved run", async () => {
    reply([
      'event: working\ndata: {"agent":"supervisor"}\n\n: still working\n\nevent: st',
      'ep\ndata: {"agent":"supervisor","task":"Plan"}\n',
      '\nevent: done\ndata: {"id":"r1"}\n\n',
    ]);
    const progress = vi.fn();
    await expect(askQuestion(request, progress)).resolves.toEqual({ id: "r1" });
    expect(progress.mock.calls.map(([p]) => p)).toEqual([
      { type: "working", agent: "supervisor" },
      { type: "step", step: { agent: "supervisor", task: "Plan" } },
    ]);
  });

  it.each([
    [['event: error\ndata: {"detail":"The stored file is missing."}\n\n'], 200, "The stored file is missing."],
    [['{"detail":"Dataset not found"}'], 404, "Dataset not found"],
    [["<html>Bad gateway</html>"], 502, "Cannot reach the AgentIQ server."],
    [['event: working\ndata: {"agent":"supervisor"}\n\n'], 200, "The connection was lost. Look under Earlier questions before asking again."],
  ])("explains a run that did not finish: %s", async (pieces, status, message) => {
    reply(pieces, status);
    const error = await askQuestion(request).catch((e: unknown) => e);
    expect(errorMessage(error)).toBe(message);
  });
});
