"use client";

import { useActionState, useState } from "react";
import Link from "next/link";
import { signIn as oauthSignIn } from "next-auth/react";
import { signInAction, signUpAction, type ActionState } from "@/app/actions/auth";

const initial: ActionState = {};

function Field({
  label,
  name,
  type,
  autoComplete,
}: {
  label: string;
  name: string;
  type: string;
  autoComplete: string;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm text-ink-soft">{label}</span>
      <input
        name={name}
        type={type}
        autoComplete={autoComplete}
        required={name !== "name"}
        className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-[15px] text-ink outline-none transition-colors focus:border-york"
      />
    </label>
  );
}

export function AuthPanel({ googleEnabled }: { googleEnabled: boolean }) {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [signInState, signInFormAction, signInPending] = useActionState(signInAction, initial);
  const [signUpState, signUpFormAction, signUpPending] = useActionState(signUpAction, initial);

  const state = mode === "signin" ? signInState : signUpState;
  const pending = mode === "signin" ? signInPending : signUpPending;

  return (
    <div className="w-full max-w-sm">
      <div className="mb-6 text-center">
        <Link href="/" className="font-display text-lg font-semibold tracking-tight text-ink">
          York Policy Assistant
        </Link>
        <p className="mt-1 text-xs text-ink-faint">
          Unofficial · not affiliated with York University
        </p>
      </div>

      <div className="rounded-2xl border border-line bg-surface p-6 shadow-[var(--shadow-soft)]">
        {/* Mode switch */}
        <div className="mb-5 grid grid-cols-2 gap-1 rounded-lg bg-surface-sunk p-1 text-sm">
          {(["signin", "signup"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              aria-pressed={mode === m}
              className={`rounded-md py-1.5 transition-colors ${
                mode === m ? "bg-surface text-ink shadow-sm" : "text-ink-soft hover:text-ink"
              }`}
            >
              {m === "signin" ? "Sign in" : "Sign up"}
            </button>
          ))}
        </div>

        {signUpState.ok && mode === "signup" ? (
          <div className="text-center">
            <p className="text-[15px] text-ink">Your account is ready.</p>
            <button
              onClick={() => setMode("signin")}
              className="mt-3 rounded-lg bg-york px-4 py-2 text-sm font-medium text-white"
            >
              Continue to sign in
            </button>
          </div>
        ) : (
          <form action={mode === "signin" ? signInFormAction : signUpFormAction} className="space-y-3">
            {mode === "signup" && (
              <Field label="Name (optional)" name="name" type="text" autoComplete="name" />
            )}
            <Field label="Email" name="email" type="email" autoComplete="username" />
            <Field
              label="Password"
              name="password"
              type="password"
              autoComplete={mode === "signin" ? "current-password" : "new-password"}
            />
            {mode === "signup" && (
              <p className="text-xs text-ink-faint">At least 12 characters.</p>
            )}

            {state.error && (
              <p role="alert" aria-live="polite" className="text-sm text-caution">
                {state.error}
              </p>
            )}

            <button
              type="submit"
              disabled={pending}
              className="w-full rounded-lg bg-york py-2.5 text-sm font-medium text-white transition disabled:opacity-50"
            >
              {pending ? "Please wait…" : mode === "signin" ? "Sign in" : "Create account"}
            </button>
          </form>
        )}

        {googleEnabled && (
          <>
            <div className="my-4 flex items-center gap-3 text-xs text-ink-faint">
              <span className="h-px flex-1 bg-line" /> or <span className="h-px flex-1 bg-line" />
            </div>
            <button
              onClick={() => oauthSignIn("google", { callbackUrl: "/" })}
              className="w-full rounded-lg border border-line bg-surface py-2.5 text-sm font-medium text-ink transition hover:bg-surface-sunk"
            >
              Continue with Google
            </button>
          </>
        )}
      </div>
    </div>
  );
}
