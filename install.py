"""Install the bundled Skill only on explicit request. Never overwrite existing installs."""

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

NAME = "codex-session-manager"
SOURCE = Path(__file__).resolve().parent / "plugins" / NAME / "skills" / NAME


def install(user_home, apply=False):
    dest = user_home / ".agents" / "skills" / NAME
    for path in (
        dest,
        user_home / ".codex" / "skills" / NAME,
        profile(user_home) / "skills" / NAME,
    ):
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


def profile(user):
    return Path(os.getenv("CODEX_HOME") or user / ".codex").expanduser()


def fingerprint(folder):
    if folder.resolve() != folder or not folder.is_dir():
        raise ValueError("unsafe directory")
    hashes = {}
    for item in folder.rglob("*"):
        if item.is_symlink() or item.resolve() != item:
            raise ValueError("linked entry")
        if item.is_dir():
            continue
        if not item.is_file() or item.stat().st_nlink != 1:
            raise ValueError("unsafe file")
        if "__pycache__" in item.parts or item.suffix == ".pyc":
            continue
        hashes[item.relative_to(folder).as_posix()] = hashlib.sha256(
            item.read_bytes()
        ).hexdigest()
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


def maintain(user, action, apply):
    dest = user / ".agents" / "skills" / NAME
    vault = user / ".agents" / "backups" / NAME
    home = profile(user)
    if home.resolve() != home or vault.resolve() != vault or dest.resolve() != dest:
        raise ValueError("linked or relative profile")
    for alt in (home / "skills" / NAME, user / ".codex" / "skills" / NAME):
        if alt.exists() or alt.is_symlink():
            raise ValueError("conflicting installation")
    releases = json.loads(Path(__file__).with_name("releases.json").read_text())

    def known(path):
        digest = fingerprint(path)
        if digest not in releases:
            raise ValueError("modified or unknown installation")
        return releases[digest]

    old = known(dest) if dest.exists() else None
    if not old and action != "rollback":
        raise ValueError("missing installation")
    source = None
    if action == "upgrade":
        source = SOURCE
        if tuple(map(int, known(source).split("."))) <= tuple(map(int, old.split("."))):
            raise ValueError("upgrade requires a newer release")
    elif action == "rollback":
        source = vault / "previous"
    elif action != "uninstall":
        raise ValueError("invalid operation")
    new = known(source) if source else None
    if (vault / "previous").exists():
        known(vault / "previous")
    if (vault / "previous").is_symlink():
        raise ValueError("linked backup")
    sys.path.insert(0, str(SOURCE / "scripts"))
    import mode

    policy = home / NAME / "policy.json"
    if policy.parent.resolve() != policy.parent:
        raise ValueError("linked state")
    config = mode.snapshot(policy)
    auto = False
    if config is not None:
        if mode.api.home != home:
            raise ValueError("wrong profile")
        auto = mode.api.read(policy)["mode"] == "auto"
        if auto:
            mode.switch("manual" if action == "uninstall" else "auto")
    if (
        action == "uninstall"
        and not auto
        and mode.START.encode() in (mode.snapshot(home / "AGENTS.md") or b"")
    ):
        raise ValueError("unowned instructions")
    result = dict(
        action=action,
        current=old,
        target=new,
        disable_auto=action == "uninstall" and auto,
        apply=apply,
    )
    if not apply:
        return result
    vault.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = vault / "maintenance.lock"
    with lock.open("x"):
        pass
    try:
        previous = vault / "previous"
        archive = vault / uuid.uuid4().hex
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=vault) as td:
            stage = Path(td) / NAME
            if source:
                shutil.copytree(
                    source, stage, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
                )
                if known(stage) != new:
                    raise ValueError("source changed")
            if (known(dest) if dest.exists() else None) != old or mode.snapshot(
                policy
            ) != config:
                raise ValueError("installation changed")
            if result["disable_auto"]:
                mode.switch("manual", True)
            moved = False
            try:
                if previous.exists():
                    previous.rename(archive)
                if old:
                    dest.rename(previous)
                    moved = True
                if source:
                    stage.rename(dest)
            except Exception:
                if moved:
                    previous.rename(dest)
                if archive.exists():
                    archive.rename(previous)
                if result["disable_auto"]:
                    mode.switch("auto", True)
                raise
        return result
    finally:
        lock.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=["install", "upgrade", "rollback", "uninstall"],
        nargs="?",
        default="install",
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    user = Path.home().resolve()
    try:
        if args.action == "install":
            print(
                "Installed" if args.apply else "Preview only", install(user, args.apply)
            )
        else:
            print(json.dumps(maintain(user, args.action, args.apply)))
    except Exception as exc:
        sys.exit(str(exc) if type(exc) is ValueError else type(exc).__name__)
