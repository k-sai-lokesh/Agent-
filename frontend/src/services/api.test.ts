import { AxiosError, AxiosHeaders, type InternalAxiosRequestConfig } from "axios";
import { describe, expect, it } from "vitest";
import { errorDetails, errorMessage } from "./api";

function failure(status: number | undefined, data: unknown = "") {
  const config = {
    method: "get",
    url: "/api/auth/me",
    data: '{"password":"do-not-show"}',
    headers: new AxiosHeaders(),
  } as InternalAxiosRequestConfig;
  const response =
    status === undefined
      ? undefined
      : { status, statusText: "", data, headers: {}, config };
  return new AxiosError("Request failed", "ERR", config, null, response);
}

describe("error messages", () => {
  it.each([undefined, 500, 502, 503, 504])("says the server is unreachable for %s", (status) => {
    expect(errorMessage(failure(status))).toBe("Cannot reach the AgentIQ server.");
  });

  it("prefers the reason the API gave", () => {
    const error = failure(500, { detail: "Internal server error" });
    expect(errorMessage(error)).toBe("Internal server error");
    expect(errorDetails(error)).not.toContain("probably not running");
  });

  it("names the request and status, and never the request body", () => {
    const details = errorDetails(failure(502));
    expect(details).toContain("GET /api/auth/me");
    expect(details).toContain("502");
    expect(details).toContain("uvicorn app.main:app");
    expect(details).not.toContain("do-not-show");
  });
});
