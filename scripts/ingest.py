"""Create or validate one complete paired snapshot. Run one publisher at a time."""

import argparse
from pathlib import Path

from src.config.settings import settings
from src.ingestion.snapshot import publish, rollback


def main(docs_path: str | None = None, *, allow_delete=(), force=False, previous=None):
    manifest = (
        rollback(previous)
        if previous
        else publish(Path(docs_path or settings.docs_path), tuple(allow_delete), force)
    )
    print(
        "Active",
        manifest["generation"],
        manifest["snapshot"],
        len(manifest["sources"]),
        "documents",
        manifest["count"],
        "chunks per store",
    )
    return manifest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--docs-path")
    cli.add_argument("--allow-delete", action="append", default=[], metavar="RELATIVE_FILE")
    cli.add_argument("--force", action="store_true")
    cli.add_argument("--rollback", dest="previous")
    main(**vars(cli.parse_args()))
