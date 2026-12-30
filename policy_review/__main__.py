"""Offline review operator CLI. Run python -m policy_review --help."""

import argparse
import json
from pathlib import Path

from policy_review.history import require
from policy_review.report import summary
from policy_review.store import load, local_output, read


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, help="Private development run folder")
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("demo")
    commands.add_parser("aggregate")
    form = commands.add_parser("issue")
    form.add_argument("stage", choices=["sources", "reference", "rating", "adjudication"])
    for cmd in (form, commands.add_parser("submit")):
        cmd.add_argument("item")
        cmd.add_argument("actor")
        cmd.add_argument("file")
    commands.add_parser("audit").add_argument("item")
    args = p.parse_args()
    if args.command == "demo":
        from policy_review.synthetic import walkthrough

        walkthrough()
        return
    require(args.run is not None, "Set --run before the command")
    ledger, labels = load(args.run)
    try:
        if args.command == "aggregate":
            print(json.dumps(summary(ledger, labels), indent=2))
        elif args.command == "issue":
            dest = local_output(args.run, args.file)
            require(not dest.exists(), "Use a fresh form name")
            packet = ledger.packet(args.stage, args.item, args.actor)
            # The owner inspects all candidate documents. The reference author only
            # receives the approved set. No retrieval order is used in either stage.
            if args.stage in ("sources", "reference"):
                names = ledger.pages if args.stage == "sources" else packet["evidence"]["approved"]
                docs = dest.with_suffix(".sources.json")
                with docs.open("x", encoding="utf8") as f:
                    json.dump({n: ledger.pages[n] for n in sorted(names)}, f, ensure_ascii=False)
            with dest.open("x", encoding="utf8") as f:
                json.dump(packet, f, indent=2, ensure_ascii=False)
            print("Private form", dest)
        elif args.command == "submit":
            packet = read(local_output(args.run, args.file))
            print("Recorded revision", ledger.submit(args.item, args.actor, packet))
        else:
            for row in ledger.db.execute(
                "SELECT seq,at_utc,stage,actor,binding FROM events WHERE item=? ORDER BY seq",
                (args.item,),
            ):
                print(*row)
    finally:
        ledger.close()


if __name__ == "__main__":
    main()
