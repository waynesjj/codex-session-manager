"""Plan or explicitly apply one profile's mode. No Desktop writes."""

import argparse
import json
import os
import sys
import uuid
from pathlib import Path

import guard as api
import initialize

START = "<!-- codex-session-manager:start -->"
END = "<!-- codex-session-manager:end -->"
RULE = (
    "新聊天首次明确任务或主任务阶段变化时，读取 ~/.agents/skills/codex-session-manager/SKILL.md，"
    "仅在 guard.py check --auto 允许时按其规则管理当前桌面聊天。尊重手动修改和禁止变更的要求，失败不阻塞主任务。"
)
MODES = ("preview", "manual", "auto")


def snapshot(path):
    api.require(
        path.resolve() == path and not path.is_symlink(), "linked file; stopped"
    )
    if not path.exists():
        return None
    api.require(
        path.is_file() and path.stat().st_nlink == 1, "not a regular private file"
    )
    return path.read_bytes()


def replace(path, before, after):
    api.require(snapshot(path) == before, "concurrent change")
    if before == after:
        return
    if after is None:
        path.unlink()
        return
    tmp = path.with_name("." + uuid.uuid4().hex + ".tmp")
    try:
        with tmp.open("xb") as out:
            os.chmod(tmp, 0o600)
            out.write(after)
        api.require(snapshot(path) == before, "concurrent change")
        if before is None:
            os.link(tmp, path)
        else:
            os.chmod(tmp, path.stat().st_mode & 0o777)
            tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def block(newline):
    return newline.join([START, RULE, END, ""]).encode("utf8")


def plan(cfg, target, raw):
    data = raw or b""
    data.decode("utf-8-sig")
    api.require(b"\x00" not in data, "unsupported encoding")
    updated = dict(cfg, mode=target)
    if target == "auto":
        api.require(
            not (api.home / "AGENTS.override.md").exists(), "global override present"
        )
        if cfg["mode"] == "auto":
            plan(cfg, "manual", raw)
            return cfg, raw
        api.require(
            b"codex-session-manager" not in data, "existing instructions; stopped"
        )
        nl = "\r\n" if b"\r\n" in data else "\n"
        sep = nl if data and not data.endswith(b"\n") else ""
        updated["instructions"] = {
            "created": raw is None,
            "newline": nl,
            "separator": sep,
        }
        return updated, data + sep.encode() + block(nl)
    if cfg["mode"] != "auto":
        return updated, raw
    meta = updated.pop("instructions")
    nl = meta["newline"]
    api.require(
        nl in ("\n", "\r\n") and meta["separator"] in ("", nl), "invalid metadata"
    )
    chunk = meta["separator"].encode() + block(nl)
    api.require(
        data.count(START.encode())
        == data.count(END.encode())
        == data.count(chunk)
        == 1,
        "managed block missing, duplicated or edited; stopped",
    )
    left, right = data.split(chunk, 1)
    # Keep a line break separating any new user text.
    if right and left and not left.endswith(b"\n"):
        left += nl.encode()
    result = left + right
    return updated, None if meta["created"] and not result else result


def switch(target=None, apply=False):
    api.verify_home()
    policy = api.state / "policy.json"
    config = snapshot(policy)
    api.require(config is not None, "initialize first")
    cfg = api.read(policy)
    api.require(json.loads(config) == cfg, "policy changed")
    old = cfg["mode"]
    if not target:
        return {"mode": old}
    api.require(target in MODES, "unknown mode")
    path = api.home / "AGENTS.md"
    touches = "auto" in (old, target)
    if target == "auto":
        initialize.validate_schema()
        initialize.verify_mapping(cfg)
        api.require(
            (api.root / "SKILL.md").samefile(
                Path.home() / ".agents/skills/codex-session-manager/SKILL.md"
            ),
            "install this Skill before enabling auto",
        )
    before = snapshot(path) if touches else None
    updated, after = plan(cfg, target, before)
    result = {
        "mode": old,
        "target": target,
        "instructionsChanged": before != after,
        "applied": False,
    }
    if not apply or old == target:
        return result
    lock = api.state / "adopt.lock"
    with lock.open("x"):
        pass
    try:
        api.require(snapshot(policy) == config, "stale policy")
        if before != after:
            backup = api.state / ("before-mode-" + uuid.uuid4().hex)
            backup.mkdir(mode=0o700)
            (backup / "policy.json").write_bytes(config)
            if before is not None:
                (backup / "AGENTS.md").write_bytes(before)
            result["backup"] = backup.name
            replace(path, before, after)
        try:
            replace(
                policy,
                config,
                json.dumps(updated, ensure_ascii=False, indent=2).encode(),
            )
        except Exception:
            if before != after:
                replace(path, after, before)
            raise
        return dict(result, mode=target, applied=True)
    finally:
        lock.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("target", choices=MODES, nargs="?")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(switch(args.target, args.apply)))
    except Exception as exc:
        print(
            json.dumps(
                {"error": str(exc) if type(exc) is ValueError else type(exc).__name__}
            )
        )
        sys.exit(1)
