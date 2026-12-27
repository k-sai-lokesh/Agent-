import axios from "axios";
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
