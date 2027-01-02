import type { Dashboard } from "../types/dashboard";
import { api } from "./api";

export async function getDashboard(): Promise<Dashboard> {
  // getTimezoneOffset is minutes behind UTC; the API wants minutes ahead.
  const params = { utc_offset: -new Date().getTimezoneOffset() };
  return (await api.get<Dashboard>("/api/dashboard", { params })).data;
}
