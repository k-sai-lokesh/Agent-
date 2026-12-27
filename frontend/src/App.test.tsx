import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { getHealth, getReadiness } from "./services/api";

vi.mock("./services/api");

function renderApp() {
  const client = new QueryClient();
  client.setDefaultOptions({ queries: { retryDelay: 0 } });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
}

const row = (name: string) => screen.getByText(name).closest("li")!;

describe("App system status", () => {
  beforeEach(() => vi.resetAllMocks());

  it("shows both services online", async () => {
    vi.mocked(getHealth).mockResolvedValue({ status: "ok", service: "AgentIQ", version: "0.1.0" });
    vi.mocked(getReadiness).mockResolvedValue({ status: "ready", database: "up" });
    renderApp();
    await vi.waitFor(() => expect(row("Database")).toHaveTextContent("Online"));
    expect(row("API")).toHaveTextContent("Online");
  });

  it("shows the database offline while the API is up", async () => {
    vi.mocked(getHealth).mockResolvedValue({ status: "ok", service: "AgentIQ", version: "0.1.0" });
    vi.mocked(getReadiness).mockResolvedValue({ status: "not_ready", database: "down" });
    renderApp();
    await vi.waitFor(() => expect(row("Database")).toHaveTextContent("Offline"));
    expect(row("API")).toHaveTextContent("Online");
  });

  it("shows everything offline when the API cannot be reached", async () => {
    vi.mocked(getHealth).mockRejectedValue(new Error("network"));
    vi.mocked(getReadiness).mockRejectedValue(new Error("network"));
    renderApp();
    await vi.waitFor(() => expect(row("API")).toHaveTextContent("Offline"));
    await vi.waitFor(() => expect(row("Database")).toHaveTextContent("Offline"));
  });
});
