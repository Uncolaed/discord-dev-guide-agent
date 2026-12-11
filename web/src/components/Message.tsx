import { Activity, CircleAlert, Clock, Loader2, Search, Wrench } from "lucide-react";
import { Tooltip } from "radix-ui";
import type { ReactNode } from "react";

import { cn, type Turn } from "../lib/agent";

const TOOL_ICON: Record<string, ReactNode> = {
  search_discord_docs: <Search className="size-3.5" />,
  get_time: <Clock className="size-3.5" />,
  get_discord_status: <Activity className="size-3.5" />,
};

/** Bold, `inline code`, fenced blocks and doc citations. Everything else stays literal. */
function renderAnswer(text: string) {
  const blocks = text.split(/(```[\s\S]*?```)/g);
  return blocks.map((block, index) => {
    if (block.startsWith("```")) {
      const body = block.replace(/^```[^\n]*\n?/, "").replace(/```$/, "");
      return (
        <pre key={index}>
          <code>{body}</code>
        </pre>
      );
    }
    return <span key={index}>{renderInline(block)}</span>;
  });
}

function renderInline(text: string): ReactNode[] {
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|developers\/[\w./-]+\.mdx[^\n]*)/g;
  const nodes: ReactNode[] = [];
  let cursor = 0;
  for (const match of text.matchAll(pattern)) {
    const start = match.index ?? 0;
    if (start > cursor) nodes.push(text.slice(cursor, start));
    const token = match[0];
    if (token.startsWith("**")) {
      nodes.push(<strong key={start}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("`")) {
      nodes.push(<code key={start}>{token.slice(1, -1)}</code>);
    } else {
      nodes.push(
        <span key={start} className="text-accent-foreground">
          {token}
        </span>,
      );
    }
    cursor = start + token.length;
  }
  if (cursor < text.length) nodes.push(text.slice(cursor));
  return nodes;
}

export function Message({ turn }: { turn: Turn }) {
  return (
    <div className="flex flex-col gap-2.5">
      <div className="ml-auto max-w-[85%] rounded-[var(--radius)] rounded-br-sm bg-primary px-3.5 py-2.5 text-[13.5px] leading-relaxed text-primary-foreground">
        {turn.question}
      </div>

      <div className="max-w-[92%] space-y-2.5">
        {turn.tools.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {turn.tools.map((tool, index) => (
              <Tooltip.Provider key={`${tool.name}-${index}`} delayDuration={200}>
                <Tooltip.Root>
                  <Tooltip.Trigger asChild>
                    <span
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[11px]",
                        tool.chars === undefined
                          ? "border-transparent bg-accent text-accent-foreground"
                          : "border-border bg-secondary text-muted-foreground",
                      )}
                    >
                      {TOOL_ICON[tool.name] ?? <Wrench className="size-3.5" />}
                      {tool.name}
                      {tool.chars !== undefined && (
                        <span className="text-muted-foreground/70">
                          {tool.chars} chars · {tool.seconds}s
                        </span>
                      )}
                    </span>
                  </Tooltip.Trigger>
                  <Tooltip.Portal>
                    <Tooltip.Content
                      sideOffset={6}
                      className="z-50 rounded-md border border-border bg-card px-2.5 py-1.5 font-mono text-[11px] text-muted-foreground shadow-sm"
                    >
                      {JSON.stringify(tool.args)}
                    </Tooltip.Content>
                  </Tooltip.Portal>
                </Tooltip.Root>
              </Tooltip.Provider>
            ))}
          </div>
        )}

        <div
          className={cn(
            "prose-answer rounded-[var(--radius)] border bg-card px-4 py-3 text-[13.5px] leading-relaxed text-card-foreground",
            turn.error ? "border-destructive/40" : "border-border",
          )}
        >
          {turn.error ? (
            <div className="space-y-1.5 text-destructive">
              <div className="flex items-center gap-2 font-medium">
                <CircleAlert className="size-4" />
                {turn.error.kind}
              </div>
              <div>{turn.error.message}</div>
              {turn.error.fix && <div className="text-muted-foreground">{turn.error.fix}</div>}
            </div>
          ) : turn.answer ? (
            renderAnswer(turn.answer)
          ) : (
            <span className="inline-flex items-center gap-2 text-muted-foreground">
              <Loader2 className="size-3.5 animate-spin" />
              thinking
            </span>
          )}
        </div>

        {turn.latency !== undefined && (
          <div className="pl-1 text-[11px] text-muted-foreground">
            {turn.latency}s · {turn.tools.length} tool call{turn.tools.length === 1 ? "" : "s"}
          </div>
        )}
      </div>
    </div>
  );
}
