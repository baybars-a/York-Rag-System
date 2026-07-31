export function GroundingBadge({ refused, count }: { refused: boolean; count: number }) {
  const label = refused
    ? "Not covered in the policy corpus"
    : `Grounded · ${count} source${count === 1 ? "" : "s"}`;
  const color = refused ? "var(--caution)" : "var(--grounded)";
  return (
    <span
      aria-label={refused ? "Not covered in the policy corpus" : `Answer grounded in ${count} sources`}
      className="inline-flex items-center gap-2 rounded-full bg-surface-sunk px-2.5 py-1 font-mono text-xs text-ink-soft"
    >
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: color }} />
      {label}
    </span>
  );
}
