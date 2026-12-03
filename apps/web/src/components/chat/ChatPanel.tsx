"use client";

// Chat sidebar (ARCH-201). The assistant only proposes; Apply calls the existing edits route with the
// proposal's op and then opens the new revision with this panel still open.
import { useEffect, useRef, useState } from "react";

import Citations from "@/components/chat/Citations";
import ProposalCard from "@/components/chat/ProposalCard";
import { api, ApiError, errorText } from "@/lib/api";
import type { ChatMessage, ChatState } from "@/lib/types";

const OPEN_KEY = "archmind.chat.open";
const APPLIED_KEY = "archmind.chat.applied";

function reason(e: unknown): string {
  if (e instanceof ApiError && e.detail && typeof e.detail === "object" && "message" in e.detail) {
    return String((e.detail as { message: unknown }).message);
  }
  return errorText(e);
}

/** Reads and writes the open/closed choice; the first render is closed so server and browser agree. */
export function useChatOpen(): [boolean, (v: boolean) => void] {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const saved = localStorage.getItem(OPEN_KEY);
    setOpen(saved === null ? window.innerWidth >= 1024 : saved === "1");
  }, []);
  return [
    open,
    (v) => {
      localStorage.setItem(OPEN_KEY, v ? "1" : "0");
      setOpen(v);
    },
  ];
}

export default function ChatPanel({
  optionId,
  open,
  setOpen,
}: {
  optionId: string;
  open: boolean;
  setOpen: (v: boolean) => void;
}) {
  const [state, setState] = useState<ChatState | null>(null);
  const [msgs, setMsgs] = useState<ChatMessage[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [applied, setApplied] = useState("");
  const [applyError, setApplyError] = useState<Record<string, string>>({});
  const [gone, setGone] = useState<Set<string>>(new Set());
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api<ChatState>(`/options/${optionId}/assistant`).then(
      (s) => {
        setState(s);
        setMsgs(s.messages);
      },
      (e) => setError(errorText(e)),
    );
    const a = sessionStorage.getItem(APPLIED_KEY);
    if (a) {
      const v = JSON.parse(a) as { option: string; text: string };
      if (v.option === optionId) setApplied(v.text);
      sessionStorage.removeItem(APPLIED_KEY);
    }
  }, [optionId]);

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [msgs, busy, open]);

  async function send(t: string) {
    const body = t.trim();
    if (!body || busy) return;
    setBusy(true);
    setError("");
    try {
      const r = await api<{ user: ChatMessage; assistant: ChatMessage; can_edit: boolean }>(`/options/${optionId}/assistant/messages`, {
        method: "POST",
        body: { text: body },
      });
      setMsgs((m) => [...m, r.user, r.assistant]);
      setText("");
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function apply(m: ChatMessage) {
    if (!m.proposal?.op) return;
    setBusy(true);
    setApplyError((x) => ({ ...x, [m.id]: "" }));
    try {
      // The message id is the Idempotency-Key: pressing Apply twice (or after a reload) makes one revision.
      const r = await api<{ options: { id: string; label: string }[] }>(`/options/${optionId}/edits`, {
        method: "POST",
        body: m.proposal.op,
        headers: { "Idempotency-Key": `chat-${m.id}` },
      });
      sessionStorage.setItem(APPLIED_KEY, JSON.stringify({ option: r.options[0].id, text: `Applied: ${m.proposal.summary}.` }));
      localStorage.setItem(OPEN_KEY, "1");
      window.location.href = `/options/${r.options[0].id}`;
    } catch (e) {
      setApplyError((x) => ({ ...x, [m.id]: reason(e) }));
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        data-testid="chat-open"
        className="btn fixed bottom-4 right-4 z-30 shadow-lg md:bottom-auto md:right-0 md:top-1/2 md:-translate-y-1/2 md:rounded-r-none"
      >
        Assistant
      </button>
    );
  }
  return (
    <aside
      data-testid="chat-panel"
      aria-label="Design assistant"
      className="fixed inset-0 z-40 flex flex-col overflow-x-hidden border-l border-stone-200 bg-stone-50 md:inset-auto md:bottom-0 md:right-0 md:top-14 md:w-[380px]"
    >
      <div className="flex items-center justify-between border-b border-stone-200 bg-white px-3 py-2">
        <div>
          <p className="text-sm font-semibold">Assistant</p>
          <p className="text-xs text-stone-500" data-testid="chat-provider">
            {state?.provider.label ?? "…"}
          </p>
        </div>
        <button className="btn-secondary" onClick={() => setOpen(false)} data-testid="chat-close" aria-label="Close the assistant">
          Close
        </button>
      </div>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto overflow-x-hidden px-3 py-3" data-testid="chat-messages" aria-live="polite">
        {state?.provider.unavailable && (
          <p role="alert" className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900" data-testid="chat-unavailable">
            {state.provider.unavailable}
          </p>
        )}
        {state && msgs.length === 0 && (
          <p className="text-xs text-stone-600">
            Ask about this design or describe a change. I only propose: nothing is saved until you press Apply on a preview.
          </p>
        )}
        {msgs.map((m) => (
          <div key={m.id} className={m.role === "user" ? "flex justify-end" : ""} data-testid={`chat-${m.role}`}>
            <div className={`min-w-0 max-w-full rounded-lg px-3 py-2 text-sm ${m.role === "user" ? "bg-stone-900 text-white" : "border border-stone-200 bg-white"}`}>
              <p className="whitespace-pre-wrap break-words">{m.text}</p>
              {m.proposal && !gone.has(m.id) && (
                <ProposalCard
                  p={m.proposal}
                  canEdit={state?.can_edit ?? false}
                  busy={busy}
                  error={applyError[m.id] ?? ""}
                  onApply={() => apply(m)}
                  onDiscard={() => setGone((g) => new Set(g).add(m.id))}
                />
              )}
              <Citations items={m.citations} />
            </div>
          </div>
        ))}
        {applied && (
          <p className="rounded border border-stone-300 bg-white p-2 text-sm" data-testid="chat-applied">
            {applied}
          </p>
        )}
        {busy && <p className="text-xs text-stone-500">Working…</p>}
        <div ref={end} />
      </div>
      <div className="border-t border-stone-200 bg-white p-3">
        {error && (
          <p role="alert" className="mb-2 text-xs text-red-700" data-testid="chat-error">
            {error}
          </p>
        )}
        <div className="mb-2 flex flex-wrap gap-1" data-testid="chat-examples">
          {(state?.examples ?? []).map((x) => (
            <button key={x} className="max-w-full rounded-full border border-stone-300 bg-white px-2 py-1 text-left text-xs hover:bg-stone-100" onClick={() => setText(x)}>
              {x}
            </button>
          ))}
        </div>
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            send(text);
          }}
        >
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={state?.max_chars ?? 1000}
            placeholder="Ask or describe a change"
            aria-label="Message to the assistant"
            data-testid="chat-input"
            className="input min-w-0"
          />
          <button className="btn" disabled={busy || !text.trim()} data-testid="chat-send">
            Send
          </button>
        </form>
      </div>
    </aside>
  );
}
