import type { Final } from "@/lib/outcome";

export function GroundingBadge({
  status,
  count,
}: {
  status: Final["status"];
  count: number;
}) {
  const labels = {
    answer: "Sources retrieved · " + count,
    refused: "Insufficient evidence",
    clarify: "More detail needed",
  };
  return (
    <p className="text-sm font-semibold text-ink-soft">{labels[status]}</p>
  );
}
