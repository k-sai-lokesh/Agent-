import axios from "axios";
import type { LoginData, RegisterData, Session, User } from "../types/auth";
import type { Health, Readiness } from "../types/health";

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

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail: unknown = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (!error.response) return "Cannot reach the server.";
  }
  return "Something went wrong. Please try again.";
}
