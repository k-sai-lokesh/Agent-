import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { getLlm } from "../services/agents";

const KEY = "agentiq.useGemini";

function remembered(): boolean {
  try {
    return localStorage.getItem(KEY) !== "no";
  } catch {
    return true; // storage can be blocked; the choice then lasts until the page closes
  }
}

/** Whether Gemini is set up on the server, and whether this person wants it for questions. */
export function useGeminiChoice() {
  const llm = useQuery({ queryKey: ["llm"], queryFn: getLlm });
  const [wanted, setWanted] = useState(remembered);
  const available = llm.data?.available === true;

  const choose = (next: boolean) => {
    setWanted(next);
    try {
      localStorage.setItem(KEY, next ? "yes" : "no");
    } catch {
      // see remembered()
    }
  };
  return { available, use: available && wanted, choose, model: llm.data?.model ?? null };
}
