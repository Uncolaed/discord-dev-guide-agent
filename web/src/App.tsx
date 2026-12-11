import { useEffect, useRef, useState } from "react";
import { ArrowUp, Circle, RotateCcw, Sparkles } from "lucide-react";
import { Toaster, toast } from "sonner";

import { Message } from "./components/Message";
import { cn, streamQuestion, type Health, type Turn } from "./lib/agent";

const SUGGESTIONS = [
  "Why is my Activity blocked by the Content Security Policy?",
  "What is the Gateway Close Event code for Invalid Shard?",
  "Is Discord down right now?",
  "Give me the .env variables for the Linked Roles tutorial",
];

export default function App() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [health, setHealth] = useState<Health | null>(null);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    fetch("/health")
      .then((response) => response.json())
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    bottom.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
  }, [turns]);

  function patch(id: string, update: (turn: Turn) => Turn) {
    setTurns((current) => current.map((turn) => (turn.id === id ? update(turn) : turn)));
  }

  async function ask(question: string) {
    const trimmed = question.trim();
    if (!trimmed || busy) return;
    const id = crypto.randomUUID();
    setDraft("");
    setBusy(true);
    setTurns((current) => [
      ...current,
      { id, question: trimmed, answer: "", tools: [], streaming: true },
    ]);

    try {
      await streamQuestion(trimmed, threadId, {
        onThread: setThreadId,
        onText: (delta) => patch(id, (turn) => ({ ...turn, answer: turn.answer + delta })),
        onToolCall: (call) =>
          patch(id, (turn) => ({ ...turn, tools: [...turn.tools, call] })),
        onToolResult: (result) =>
          patch(id, (turn) => ({
            ...turn,
            tools: turn.tools.map((tool, index) =>
              tool.name === result.name && tool.chars === undefined && index === turn.tools.length - 1
                ? { ...tool, chars: result.chars, seconds: result.seconds }
                : tool,
            ),
          })),
        onDone: (latency) => patch(id, (turn) => ({ ...turn, latency, streaming: false })),
        onError: (error) => {
          patch(id, (turn) => ({ ...turn, error, streaming: false }));
          toast.error(error.message);
        },
      });
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      patch(id, (turn) => ({
        ...turn,
        streaming: false,
        error: { kind: "network", message, fix: "is the server still running?" },
      }));
      toast.error(message);
    } finally {
      patch(id, (turn) => ({ ...turn, streaming: false }));
      setBusy(false);
      input.current?.focus();
    }
  }

  const unavailable = health?.error;

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-3xl flex-col px-5 pt-8 pb-40">
      <Toaster position="top-center" richColors />

      <header className="mb-1 flex items-center gap-2.5">
        <Circle
          className={cn("size-2.5 fill-current", unavailable ? "text-destructive" : "text-success")}
          strokeWidth={0}
        />
        <h1 className="text-[17px] font-semibold tracking-tight">Discord docs agent</h1>
        <span className="ml-auto rounded-full border border-border bg-card px-2.5 py-1 font-mono text-[11px] text-muted-foreground">
          {health ? `${health.indexed_chunks} chunks · ${health.model ?? "no model"}` : "connecting"}
        </span>
      </header>
      <p className="mb-7 text-[13px] text-muted-foreground">
        Activities and tutorial questions, answered from the official docs with citations.
      </p>

      {unavailable && (
        <div className="mb-6 rounded-[var(--radius)] border border-destructive/40 bg-card px-4 py-3 text-[13px] text-destructive">
          <div className="font-medium">The server cannot answer yet</div>
          <div className="mt-1 break-words text-muted-foreground">{unavailable}</div>
        </div>
      )}

      {turns.length === 0 ? (
        <div className="rounded-[var(--radius)] border border-border bg-card p-6">
          <div className="mb-3 flex items-center gap-2 text-[13px] font-medium text-muted-foreground">
            <Sparkles className="size-4" />
            Try one of these
          </div>
          <div className="grid gap-2">
            {SUGGESTIONS.map((suggestion) => (
              <button
                key={suggestion}
                onClick={() => ask(suggestion)}
                disabled={busy || Boolean(unavailable)}
                className="rounded-md border border-border bg-background px-3 py-2 text-left text-[13px] transition-colors hover:bg-accent hover:text-accent-foreground disabled:opacity-50"
              >
                {suggestion}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-7">
          {turns.map((turn) => (
            <Message key={turn.id} turn={turn} />
          ))}
        </div>
      )}
      <div ref={bottom} />

      <div className="fixed inset-x-0 bottom-0 bg-gradient-to-t from-background via-background/95 to-transparent">
        <div className="mx-auto w-full max-w-3xl px-5 pt-10 pb-6">
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void ask(draft);
            }}
            className="flex items-end gap-2 rounded-[var(--radius)] border border-input bg-card p-2 pl-3.5 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/15"
          >
            <textarea
              ref={input}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  void ask(draft);
                }
              }}
              rows={1}
              placeholder="Ask about Activities or a tutorial…"
              disabled={busy}
              className="max-h-32 flex-1 resize-none bg-transparent py-2 text-[13.5px] outline-none placeholder:text-muted-foreground disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={busy || !draft.trim()}
              className="inline-flex size-9 shrink-0 items-center justify-center rounded-md bg-primary text-primary-foreground transition-opacity disabled:opacity-40"
              aria-label="Ask"
            >
              {busy ? <RotateCcw className="size-4 animate-spin" /> : <ArrowUp className="size-4" />}
            </button>
          </form>
          <div className="mt-2 flex items-center justify-between px-1 text-[11px] text-muted-foreground">
            <span>Enter to send · Shift+Enter for a new line</span>
            {threadId && <span className="font-mono">thread {threadId}</span>}
          </div>
        </div>
      </div>
    </div>
  );
}
