import axios from "axios";
import type { LoginData, RegisterData, Session, User } from "../types/auth";
import type { Health, Readiness } from "../types/health";
import { ServerError } from "./stream";

// Empty base URL = same origin (Vite proxy in development, Nginx in Docker).
export const api = axios.create({ baseURL: import.meta.env.VITE_API_URL ?? "", timeout: 10_000 });

export async function getHealth(): Promise<Health> {
  return (await api.get<Health>("/health")).data;
}

export async function getReadiness(): Promise<Readiness> {
  // 503 is a meaningful answer ("database down"), not a transport failure.
  const response = await api.get<Readiness>("/ready", {
    validateStatus: (status) => status === 200 || status === 503,
  });
  return response.data;
}

// The session lives in an HttpOnly cookie that the browser sends by itself,
// so no token is ever handled or stored in JavaScript.

export async function getCurrentUser(): Promise<User | null> {
  const response = await api.get<User>("/api/auth/me", {
    validateStatus: (status) => status === 200 || status === 401,
  });
  return response.status === 200 ? response.data : null;
}

export async function login(data: LoginData): Promise<User> {
  return (await api.post<User>("/api/auth/login", data)).data;
}

export async function register(data: RegisterData): Promise<User> {
  return (await api.post<User>("/api/auth/register", data)).data;
}

export async function logout(): Promise<void> {
  // 401 means the session had already ended, which is still "signed out".
  await api.post("/api/auth/logout", null, {
    validateStatus: (status) => status === 204 || status === 401,
  });
}

export async function listSessions(): Promise<Session[]> {
  return (await api.get<Session[]>("/api/auth/sessions")).data;
}

const UNREACHABLE = "Cannot reach the AgentIQ server.";

/**
 * The API always explains its errors in `detail`. A gateway status, or a 500
 * without one, comes from the proxy in front of it: the API did not answer.
 */
function serverDidNotAnswer(status: number | undefined): boolean {
  return status === undefined || [500, 502, 503, 504].includes(status);
}

export function errorMessage(error: unknown): string {
  if (error instanceof ServerError) {
    if (error.detail) return error.detail;
    if (serverDidNotAnswer(error.status || undefined)) return UNREACHABLE;
  }
  if (axios.isAxiosError(error)) {
    const detail: unknown = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (serverDidNotAnswer(error.response?.status)) return UNREACHABLE;
  }
  return "Something went wrong. Please try again.";
}

/** What failed, for the developer. Never includes request bodies, so no passwords. */
export function errorDetails(error: unknown): string {
  if (!axios.isAxiosError(error)) return String(error);
  const { config, response, message, code } = error;
  const lines = [
    `Request: ${config?.method?.toUpperCase() ?? "?"} ${config?.url ?? "?"}`,
    `Status: ${response ? `${response.status} ${response.statusText}`.trim() : "no response"}`,
    `Error: ${[code, message].filter(Boolean).join(" - ")}`,
  ];
  const detail: unknown = response?.data?.detail;
  if (typeof detail === "string") lines.push(`Server says: ${detail}`);
  else if (serverDidNotAnswer(response?.status)) {
    lines.push(
      "",
      "The backend is probably not running. In a second terminal:",
      "  cd backend",
      "  .\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --reload --port 8000",
      "Then read that terminal for errors.",
    );
  }
  return lines.join("\n");
}

export async function updateProfile(full_name: string): Promise<User> {
  return (await api.patch<User>("/api/auth/me", { full_name })).data;
}

export async function changePassword(data: {
  current_password: string;
  new_password: string;
}): Promise<void> {
  await api.post("/api/auth/password", data);
}

export async function revokeSession(id: string): Promise<void> {
  await api.delete(`/api/auth/sessions/${id}`);
}

export async function deleteAccount(password: string): Promise<void> {
  await api.post("/api/auth/delete-account", { password });
}
