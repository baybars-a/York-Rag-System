"""Create matching local-only environment files once. Existing files stay untouched."""

import os
import secrets
from pathlib import Path


def setup(root: Path) -> None:
    paths = (root / ".env", root / "web" / ".env")
    if any(p.exists() or p.is_symlink() for p in paths):
        raise FileExistsError("Existing configuration. Merge missing example keys manually.")
    values = {name: secrets.token_urlsafe(36) for name in ("AUTH_SECRET", "API_SHARED_SECRET")}
    templates = [p.with_name(".env.example").read_text(encoding="utf8") for p in paths]
    for path, text in zip(paths, templates, strict=True):
        for name, value in values.items():
            text = text.replace(name + "=\n", name + "=" + value + "\n")
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf8") as out:
            out.write(text)


if __name__ == "__main__":
    setup(Path.cwd())
    print("Created .env and web/.env for localhost. Keep both files private.")
