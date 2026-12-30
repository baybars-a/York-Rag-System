"use client";

import { useEffect, useRef, useState } from "react";
import { useSession } from "next-auth/react";
import { useChat } from "@/lib/useChat";
import { TopBar } from "@/components/TopBar";
import { Hero } from "@/components/Hero";
import { Conversation } from "@/components/Conversation";
import { Composer } from "@/components/Composer";
import { HistoryDrawer } from "@/components/HistoryDrawer";

export default function Home() {
  const { data, status } = useSession();
  if (status === "loading")
    return (
      <main role="status" className="p-6">
        Checking session…
      </main>
    );
  const owner = data?.user?.id;
  return <Workspace key={owner ?? "guest"} owner={owner} />;
}

function Workspace({ owner }: { owner?: string }) {
  const { turns, busy, conversationId, notice, send, stop, reset, load } =
    useChat(owner);
  const [historyOpen, setHistoryOpen] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const hasConversation = turns.length > 0;

  useEffect(() => {
    const last = turns.at(-1);
    if (last?.answer?.status === "answer") {
      // A long extract must open at its heading and source notice.
      document.getElementById("turn-" + last.id)?.scrollIntoView({ block: "start" });
    } else {
      endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [turns]);

  return (
    <div className="flex min-h-dvh flex-col">
      <TopBar
        hasConversation={hasConversation}
        onReset={reset}
        onOpenHistory={() => setHistoryOpen(true)}
      />

      <main className="flex-1">
        {notice && (
          <p role="status" className="text-center">
            {notice}
          </p>
        )}
        {hasConversation ? (
          <Conversation turns={turns} />
        ) : (
          <Hero onPick={send} />
        )}
        <div ref={endRef} />
      </main>

      <div className="sticky bottom-0 z-10 bg-gradient-to-t from-bg via-bg to-transparent pb-4 pt-3">
        <Composer onSend={send} busy={busy} onStop={stop} />
      </div>

      <HistoryDrawer
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
        onSelect={load}
        onDeleted={reset}
        currentId={conversationId}
      />
    </div>
  );
}
