import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export type ToolCall = { name: string; args: Record<string, unknown> };
export type ToolResult = { name: string; chars: number; seconds: number };

export type Turn = {
  id: string;
  question: string;
  answer: string;
  tools: (ToolCall & { chars?: number; seconds?: number })[];
  latency?: number;
  error?: { kind: string; message: string; fix?: string };
  streaming: boolean;
};

export type Health = {
  status: string;
  indexed_chunks: number;
  provider: string | null;
  model: string | null;
  error: string | null;
};

/** Server-sent events from POST /ask/stream, one JSON object per frame. */
type Frame =
  | { type: "thread"; thread_id: string }
  | { type: "text"; delta: string }
  | { type: "tool_call"; name: string; args: Record<string, unknown> }
  | { type: "tool_result"; name: string; chars: number; seconds: number }
  | { type: "done"; answer: string; latency_s: number; tool_calls: string[] }
  | { type: "error"; kind: string; message: string; fix?: string };

export async function streamQuestion(
  question: string,
  threadId: string | null,
  handlers: {
    onThread: (id: string) => void;
    onText: (delta: string) => void;
    onToolCall: (call: ToolCall) => void;
    onToolResult: (result: ToolResult) => void;
    onDone: (latency: number, tools: string[]) => void;
    onError: (error: { kind: string; message: string; fix?: string }) => void;
  },
) {
  const response = await fetch("/ask/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, thread_id: threadId }),
  });

  if (!response.ok) {
    // FastAPI puts the reason in {"detail": ...}; surface it instead of a bare status.
    let reason = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      if (body.detail) reason = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* not JSON */
    }
    handlers.onError({ kind: "http", message: reason });
    return;
  }

  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      if (!frame.startsWith("data: ")) continue;
      const event = JSON.parse(frame.slice(6)) as Frame;
      switch (event.type) {
        case "thread":
          handlers.onThread(event.thread_id);
          break;
        case "text":
          handlers.onText(event.delta);
          break;
        case "tool_call":
          handlers.onToolCall({ name: event.name, args: event.args });
          break;
        case "tool_result":
          handlers.onToolResult({ name: event.name, chars: event.chars, seconds: event.seconds });
          break;
        case "done":
          handlers.onDone(event.latency_s, event.tool_calls);
          break;
        case "error":
          handlers.onError({ kind: event.kind, message: event.message, fix: event.fix });
          break;
      }
    }
  }
}
