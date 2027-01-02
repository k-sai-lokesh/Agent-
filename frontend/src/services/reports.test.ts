import { AxiosError } from "axios";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, errorMessage } from "./api";
import { downloadReport } from "./reports";

afterEach(() => vi.restoreAllMocks());

describe("report download", () => {
  it("saves the file under the name the server gave it", async () => {
    vi.spyOn(api, "get").mockResolvedValue({
      data: new Blob(["%PDF"]),
      headers: { "content-disposition": 'attachment; filename="agentiq-sales.pdf"' },
    });
    URL.createObjectURL = vi.fn(() => "blob:report");
    const clicked: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      clicked.push(this.download);
    });
    await downloadReport("p1", "pdf");
    expect(clicked).toEqual(["agentiq-sales.pdf"]);
  });

  it("reads the server's explanation out of the refused file", async () => {
    const error = new AxiosError("refused");
    const body = new Blob([JSON.stringify({ detail: "Try another format." })]);
    error.response = { status: 503, data: body } as never;
    vi.spyOn(api, "get").mockRejectedValue(error);
    const failure = await downloadReport("p1", "pdf").catch((e: unknown) => e);
    expect(errorMessage(failure)).toBe("Try another format.");
  });
});
