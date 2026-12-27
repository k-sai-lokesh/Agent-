export interface Health {
  status: "ok";
  service: string;
  version: string;
}

export interface Readiness {
  status: "ready" | "not_ready";
  database: "up" | "down";
}
