import type { Turn } from "@/lib/types";
import { MessageUser } from "./MessageUser";
import { MessageAssistant } from "./MessageAssistant";

export function Conversation({ turns }: { turns: Turn[] }) {
  return (
    <div className="mx-auto max-w-3xl space-y-8 px-4 py-8">
      {turns.map((t) => (
        <div key={t.id} id={"turn-" + t.id} className="animate-rise scroll-mt-32 space-y-4">
          <MessageUser text={t.query} />
          <MessageAssistant turn={t} />
        </div>
      ))}
    </div>
  );
}
