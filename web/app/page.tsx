"use client";

import { useEffect, useRef, useState } from "react";
import { useChat } from "@/lib/useChat";
import { TopBar } from "@/components/TopBar";
import { Hero } from "@/components/Hero";
import { Conversation } from "@/components/Conversation";
import { Composer } from "@/components/Composer";
import { HistoryDrawer } from "@/components/HistoryDrawer";

export default function Home() {
  const { turns, busy, conversationId, send, stop, reset, load } = useChat();
  const [historyOpen, setHistoryOpen] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const hasConversation = turns.length > 0;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  return (
    <div className="flex min-h-dvh flex-col">
      <TopBar
        hasConversation={hasConversation}
        onReset={reset}
        onOpenHistory={() => setHistoryOpen(true)}
      />

      <main className="flex-1">
        {hasConversation ? <Conversation turns={turns} /> : <Hero onPick={send} />}
        <div ref={endRef} />
      </main>

      <div className="sticky bottom-0 z-10 bg-gradient-to-t from-bg via-bg to-transparent pb-4 pt-3">
        <Composer onSend={send} busy={busy} onStop={stop} />
      </div>

      <HistoryDrawer
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
        onSelect={load}
        currentId={conversationId}
      />
    </div>
  );
}
