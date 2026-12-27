import { useQuery } from "@tanstack/react-query";
import { getHealth, getReadiness } from "../services/api";

const options = { refetchInterval: 15_000, retry: 1 } as const;

export function useSystemStatus() {
  const health = useQuery({ queryKey: ["health"], queryFn: getHealth, ...options });
  const readiness = useQuery({ queryKey: ["ready"], queryFn: getReadiness, ...options });
  return { health, readiness };
}
