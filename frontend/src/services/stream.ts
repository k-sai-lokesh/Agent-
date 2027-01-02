/** Reading Server-Sent Events from a POST, which the browser's EventSource cannot send. */

export class ServerError extends Error {
  constructor(
    /** 0 when the server was never reached, or stopped answering. */
    readonly status: number,
    readonly detail?: string,
  ) {
    super(detail ?? `Request failed (${status})`);
    this.name = "ServerError";
  }
}

async function detailOf(response: Response): Promise<string | undefined> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    return typeof body.detail === "string" ? body.detail : undefined;
  } catch {
    return undefined; // not JSON: a proxy's error page
  }
}

function parse(block: string): { event: string; data: unknown } | null {
  let event = "";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) event = line.slice(7);
    else if (line.startsWith("data: ")) data += line.slice(6);
  }
  return event ? { event, data: JSON.parse(data) } : null; // no event: a keep-alive comment
}

/** Send `body` and call `onEvent` for each event until the server closes the stream. */
export async function postStream(
  path: string,
  body: unknown,
  onEvent: (event: string, data: unknown) => void,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${import.meta.env.VITE_API_URL ?? ""}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify(body),
    });
  } catch {
    throw new ServerError(0);
  }
  if (!response.ok || !response.body) {
    throw new ServerError(response.status, await detailOf(response));
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const chunk = await reader.read().catch(() => {
      throw new ServerError(0);
    });
    if (chunk.done) return;
    buffer += decoder.decode(chunk.value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop()!; // the last one may not have fully arrived
    for (const block of blocks) {
      const message = parse(block);
      if (message) onEvent(message.event, message.data);
    }
  }
}
