"use client";

import Link from "next/link";
import { useSession, signOut } from "next-auth/react";
import { signOutEverywhereAction } from "@/app/actions/auth";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

function AuthControls({ onOpenHistory }: { onOpenHistory: () => void }) {
  const { data: session, status } = useSession();

  if (status === "loading") return null;

  if (session?.user?.id) {
    return (
      <div className="flex flex-wrap items-center justify-end gap-1">
        <button
          onClick={onOpenHistory}
          className="rounded-full px-3 py-1.5 text-sm text-ink-soft transition-colors hover:bg-surface-sunk hover:text-ink"
        >
          History
        </button>
        <span className="hidden max-w-[16ch] truncate text-sm text-ink-soft sm:inline">
          {session.user.email}
        </span>
        <button
          onClick={() => signOut({ callbackUrl: "/" })}
          className="rounded-full px-3 py-1.5 text-sm text-ink-soft transition-colors hover:bg-surface-sunk hover:text-ink"
        >
          Sign out
        </button>
        <form action={signOutEverywhereAction}>
          <button
            type="submit"
            title="Revoke every active session, on all devices"
            className="rounded-full px-3 py-1.5 text-sm text-ink-faint transition-colors hover:bg-surface-sunk hover:text-caution"
          >
            Sign out everywhere
          </button>
        </form>
      </div>
    );
  }

  return (
    <Link
      href="/signin"
      className="rounded-full px-3 py-1.5 text-sm font-medium text-york-ink transition-colors hover:bg-surface-sunk"
    >
      Sign in
    </Link>
  );
}

export function TopBar({
  hasConversation,
  onReset,
  onOpenHistory,
}: {
  hasConversation: boolean;
  onReset: () => void;
  onOpenHistory: () => void;
}) {
  return (
    <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between border-b border-line/70 bg-bg/85 px-4 py-3 backdrop-blur-sm sm:px-6">
      <button
        onClick={onReset}
        aria-label="York Policy Assistant — home"
        className="rounded-md"
      >
        <Logo />
      </button>
      <div className="flex flex-wrap items-center justify-end gap-1">
        {hasConversation && (
          <button
            onClick={onReset}
            className="mr-1 rounded-full px-3 py-1.5 text-sm text-ink-soft transition-colors hover:bg-surface-sunk hover:text-ink"
          >
            New question
          </button>
        )}
        <AuthControls onOpenHistory={onOpenHistory} />
        <ThemeToggle />
      </div>
    </header>
  );
}
