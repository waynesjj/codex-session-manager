"""Install the bundled Skill only on explicit request. Never overwrite existing installs."""

import argparse
import shutil
import tempfile
from pathlib import Path

NAME = "codex-session-manager"
SOURCE = Path(__file__).resolve().parent / "plugins" / NAME / "skills" / NAME


def install(user_home, apply=False):
    dest = user_home / ".agents" / "skills" / NAME
    for path in (dest, user_home / ".codex" / "skills" / NAME):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Existing installation: {path}. Nothing changed.")
    if dest.resolve() != dest or any(p.is_symlink() for p in SOURCE.rglob("*")):
        raise ValueError("Refusing linked install path or linked source")
    if apply:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            staged = Path(tmp) / NAME
            shutil.copytree(
                SOURCE, staged, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
            )
            staged.rename(dest)
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(
        "Installed" if args.apply else "Preview only",
        install(Path.home().resolve(), args.apply),
    )
