/**
 * Copilot transport: streams server-sent events from POST /copilot/chat
 * (no API key ever reaches the browser; the server holds it), and loads
 * recorded conversations for offline replay.
 */
import { authHeaders, useAuth } from "@/lib/auth/session";
import { API_URL } from "@/lib/env";
import type { CopilotEvent, CopilotRecording, CopilotStatus, RecordingIndex } from "./types";

export class CopilotHttpError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function copilotStatus(signal?: AbortSignal): Promise<CopilotStatus> {
  const r = await fetch(`${API_URL}/copilot/status`, { signal, headers: authHeaders() });
  if (!r.ok) throw new CopilotHttpError(r.status, `Copilot status ${r.status}`);
  return (await r.json()) as CopilotStatus;
}

export async function streamChat(
  message: string,
  history: { role: "user" | "assistant"; content: string }[],
  onEvent: (e: CopilotEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const r = await fetch(`${API_URL}/copilot/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ message, history }),
    signal,
  });
  if (r.status === 401) {
    useAuth.getState().unauthorized();
    throw new CopilotHttpError(401, "Your session has ended. Sign in again.");
  }
  if (!r.ok || !r.body) {
    let detail = `Copilot request failed (${r.status})`;
    try {
      const b = (await r.json()) as { detail?: unknown };
      if (typeof b.detail === "string") detail = b.detail;
    } catch {
      /* non-JSON body */
    }
    throw new CopilotHttpError(r.status, detail);
  }
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i: number;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const chunk = buf.slice(0, i);
      buf = buf.slice(i + 2);
      for (const line of chunk.split("\n")) if (line.startsWith("data: ")) onEvent(JSON.parse(line.slice(6)) as CopilotEvent);
    }
  }
}

export async function loadRecordings(): Promise<RecordingIndex | null> {
  try {
    const r = await fetch("/copilot-recordings/index.json");
    return r.ok ? ((await r.json()) as RecordingIndex) : null;
  } catch {
    return null;
  }
}

export async function loadRecording(id: string): Promise<CopilotRecording | null> {
  try {
    const r = await fetch(`/copilot-recordings/${encodeURIComponent(id)}.json`);
    return r.ok ? ((await r.json()) as CopilotRecording) : null;
  } catch {
    return null;
  }
}
