import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import * as agentService from "./services/agents";
import * as api from "./services/api";
import * as dashboard from "./services/dashboard";
import * as datasets from "./services/datasets";

vi.mock("./services/api");
vi.mock("./services/dashboard");
vi.mock("./services/datasets");
vi.mock("./services/agents");

const asha = {
  id: "1",
  email: "asha@example.com",
  full_name: "Asha",
  created_at: "2026-12-27T00:00:00Z",
};

function renderAt(path: string) {
  const client = new QueryClient();
  client.setDefaultOptions({ queries: { retryDelay: 0 } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

const row = (name: string) => screen.getByText(name).closest("li")!;

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(api.getHealth).mockResolvedValue({ status: "ok", service: "AgentIQ", version: "0.2.0" });
  vi.mocked(api.getReadiness).mockResolvedValue({ status: "ready", database: "up" });
  vi.mocked(api.errorMessage).mockReturnValue("Wrong email or password");
  vi.mocked(agentService.listAgents).mockResolvedValue(
    ["Supervisor", "Predictive analyst"].map((title, index) => ({
      name: title,
      title,
      description: "",
      available: index === 0,
      phase: index === 0 ? 6 : 8,
    })),
  );
  vi.mocked(datasets.listDatasets).mockResolvedValue({
    items: [],
    total: 0,
    page: 1,
    page_size: 10,
  });
  vi.mocked(api.listSessions).mockResolvedValue([
    { id: "s1", created_at: asha.created_at, expires_at: asha.created_at, current: true },
  ]);
  vi.mocked(dashboard.getDashboard).mockResolvedValue({
    totals: { datasets: 2, rows: 1500, questions: 3, models: 1, documents: 0, reports: 0 },
    quality: { average: 91.5, checked: 2, lowest: [{ dataset_id: "d1", name: "sales.csv", score: 85 }] },
    activity: [
      {
        kind: "question",
        title: "Rank region by revenue",
        detail: "completed",
        at: asha.created_at,
        dataset_id: "d1",
        sheet: 0,
        run_id: "r1",
        report_id: null,
      },
    ],
    usage: [
      { date: "2027-01-01", questions: 1 },
      { date: "2027-01-02", questions: 2 },
    ],
    outcomes: { completed: 3 },
  });
});

describe("authentication", () => {
  it("sends a signed-out visitor to the sign-in page", async () => {
    vi.mocked(api.getCurrentUser).mockResolvedValue(null);
    renderAt("/dashboard");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it.each(["/login", "/register"])("offers a way out when %s cannot load", async (path) => {
    vi.mocked(api.getCurrentUser).mockRejectedValue(new Error("502"));
    vi.mocked(api.errorMessage).mockReturnValue("Cannot reach the AgentIQ server.");
    vi.mocked(api.errorDetails).mockReturnValue("Request: GET /api/auth/me");
    const user = renderAt(path);

    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot reach the AgentIQ server.");
    expect(screen.getByText("Request: GET /api/auth/me")).toBeInTheDocument();

    vi.mocked(api.getCurrentUser).mockResolvedValue(null);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByLabelText("Password")).toBeInTheDocument();
  });

  it("signs in and shows the home page, then signs out", async () => {
    vi.mocked(api.getCurrentUser).mockResolvedValue(null);
    vi.mocked(api.login).mockResolvedValue(asha);
    vi.mocked(api.logout).mockResolvedValue();
    const user = renderAt("/login");

    await user.type(await screen.findByLabelText("Email"), asha.email);
    await user.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Welcome, Asha")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("shows the server's error when sign-in fails", async () => {
    vi.mocked(api.getCurrentUser).mockResolvedValue(null);
    vi.mocked(api.login).mockRejectedValue(new Error("401"));
    const user = renderAt("/login");
    await user.type(await screen.findByLabelText("Email"), asha.email);
    await user.type(screen.getByLabelText("Password"), "wrong");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong email or password");
  });

  it("checks the registration form before calling the server", async () => {
    vi.mocked(api.getCurrentUser).mockResolvedValue(null);
    const user = renderAt("/register");
    await user.type(await screen.findByLabelText("Password"), "short");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("Use at least 10 characters")).toBeInTheDocument();
    expect(screen.getByText("Enter your name")).toBeInTheDocument();
    expect(api.register).not.toHaveBeenCalled();
  });
});

describe("landing page and dashboard", () => {
  it("is public and labels its moving charts as decoration", () => {
    renderAt("/");
    expect(screen.getByRole("link", { name: "Get started" })).toBeInTheDocument();
    expect(screen.getByText(/decoration, not real data/)).toBeInTheDocument();
    expect(api.listSessions).not.toHaveBeenCalled();
  });

  it("keeps one click-through background canvas across pages", async () => {
    vi.mocked(api.getCurrentUser).mockResolvedValue(null);
    const user = renderAt("/");
    const canvas = screen.getByTestId("mesh-background");
    expect(canvas).toHaveClass("pointer-events-none", "fixed");
    await user.click(screen.getByRole("link", { name: "Sign in" }));
    await screen.findByRole("heading", { name: "Sign in" });
    expect(screen.getByTestId("mesh-background")).toBe(canvas);
  });

  it("shows only true figures on the dashboard", async () => {
    vi.mocked(api.getCurrentUser).mockResolvedValue(asha);
    renderAt("/dashboard");
    expect(await screen.findByRole("img", { name: "1 of 2 agents ready" })).toBeInTheDocument();
    expect(await screen.findByText("1,500")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Rank region by revenue" })).toHaveAttribute(
      "href",
      "/ask/d1?run=r1&sheet=0",
    );
    expect(screen.getByText(/3 answered/)).toBeInTheDocument();
  });

  it("switches theme and remembers it", async () => {
    document.documentElement.classList.add("dark");
    const user = renderAt("/");
    await user.click(screen.getByRole("button", { name: "Light theme" }));
    expect(document.documentElement).not.toHaveClass("dark");
    expect(localStorage.getItem("agentiq-theme")).toBe("light");
    localStorage.clear();
  });
});

describe("system status", () => {
  beforeEach(() => {
    vi.mocked(api.getCurrentUser).mockResolvedValue(asha);
  });

  it("shows the database offline while the API is up", async () => {
    vi.mocked(api.getReadiness).mockResolvedValue({ status: "not_ready", database: "down" });
    renderAt("/dashboard");
    await screen.findByText("Welcome, Asha");
    await vi.waitFor(() => expect(row("Database")).toHaveTextContent("Offline"));
    expect(row("API")).toHaveTextContent("Online");
  });

  it("shows everything offline when the API cannot be reached", async () => {
    vi.mocked(api.getHealth).mockRejectedValue(new Error("network"));
    vi.mocked(api.getReadiness).mockRejectedValue(new Error("network"));
    renderAt("/dashboard");
    await screen.findByText("Welcome, Asha");
    await vi.waitFor(() => expect(row("API")).toHaveTextContent("Offline"));
    await vi.waitFor(() => expect(row("Database")).toHaveTextContent("Offline"));
  });
});
