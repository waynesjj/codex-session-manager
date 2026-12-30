"""Inspect only the current personal desktop thread. Never update Codex databases."""

import hashlib
import json
import os
import sqlite3
import sys
import uuid
from pathlib import Path

root = Path(__file__).resolve().parents[1]
home = (
    Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
)
WSL = sys.platform == "linux" and bool(os.getenv("WSL_DISTRO_NAME"))
state = home / "codex-session-manager"
host_id = "remote-wsl:" + os.environ["WSL_DISTRO_NAME"] if WSL else "local"


def verify_home():
    require(home.is_dir() and state.resolve() == state, "invalid state directory")
    require(not (state / "policy.json").is_symlink(), "linked configuration")
    require(
        Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        .expanduser()
        .resolve()
        == home,
        "other home",
    )
    require(
        sys.platform == "win32" or (WSL and "microsoft" in os.uname().release.lower()),
        "unsupported platform",
    )


def wsl_sections(conn, cfg):
    # Desktop creates per-host section IDs lazily. Match only unique exact names.
    labels = {label: tag for tag, (_, label) in cfg["sections"].items()}
    require(len(labels) == len(cfg["sections"]), "duplicate section label")
    result = {}
    for sid, label in conn.execute("SELECT id,name FROM thread_sections"):
        if label in labels:
            require(labels[label] not in result.values(), "ambiguous WSL section")
            result[sid] = labels[label]
    return result


def local_sections(conn, cfg):
    (data,) = conn.execute(
        "SELECT value FROM settings WHERE key='sidebar-custom-sections-v3'"
    ).fetchone()
    groups = [
        v["sections"]
        for v in json.loads(data).values()
        if any(x["id"] == cfg["sections"]["active"][0] for x in v["sections"])
    ]
    require(len(groups) == 1, "unknown sidebar")
    by_id = {x["id"]: x for x in groups[0]}
    mapping = {}
    for key, (sid, label) in cfg["sections"].items():
        entry = by_id[sid]
        local = entry["hostSectionIds"]["local"]
        require(
            local and local not in mapping and entry["name"] == label, "section changed"
        )
        mapping[local] = key
    return mapping


def report(result):
    result["hostId"] = host_id
    return result


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(file):
    data = json.loads(file.read_text(encoding="utf-8"))
    if file == state / "policy.json":
        require(
            data.get("hostId") == host_id and data.get("home") == str(home),
            "wrong host or profile",
        )
        require(
            data.get("schema") == 1
            and data.get("mode") in ("manual", "auto", "preview"),
            "unsupported configuration",
        )
    return data


def db(file):
    return sqlite3.connect((home / file).as_uri() + "?mode=ro", uri=True, timeout=2)


def valid_title(value):
    """Validate shape only. The skill checks provenance of optional identifiers."""
    import re

    return value == value.strip() and bool(
        re.fullmatch(
            r"(?:☆ )?\[[^\[\]\s][^\[\]\r\n]*\](?:\[(?![A-Za-zＡ-Ｚａ-ｚ]\s*\])[^\[\]\s][^\[\]\r\n]*\])? (?!\[)\S[^\r\n]*",
            value,
        )
    )


def adopt(tid, cfg, file, current, actual, prior, args):
    """Opt in one unsectioned historical chat. Native movement precedes commit."""
    plan = args[0] == "adopt-plan"
    rename = plan and len(args) == 4 and args[2] == "--rename"
    require(rename or len(args) == (2 if plan else 3), "invalid adoption arguments")
    tag = args[1]
    require(tag in cfg["sections"] and current.strip(), "invalid adoption target")
    require(
        not file.exists() and tid not in cfg["managed"] and prior is None,
        "already managed",
    )
    require(tid not in cfg["pinned"], "protected")
    expected = args[3] if rename else current
    if rename:
        require(valid_title(expected), "invalid normalized title")
        require(
            current.startswith(("☆", "⭐")) == expected.startswith("☆ "),
            "priority changed",
        )
    payload = json.dumps([tid, expected, tag, cfg], sort_keys=True).encode()
    token = hashlib.sha256(payload).hexdigest()
    if plan:
        require(actual is None, "existing section")
        return dict(
            threadId=tid,
            title=current,
            target=cfg["sections"][tag][0],
            section=tag,
            token=token,
            historical=tid in cfg["protected"],
            **({"renameTo": expected} if rename and expected != current else {}),
        )
    require(
        args[2] == token and actual == tag, "adoption changed or move not confirmed"
    )
    policy = state / "policy.json"
    lock = state / "adopt.lock"
    with lock.open("x", encoding="utf-8") as out:
        out.write(tid)
    try:
        require(read(policy) == cfg and not file.exists(), "stale policy or record")
        backup = state / ("before-adopt-" + uuid.uuid4().hex + ".json")
        backup.write_bytes(policy.read_bytes())
        require(
            read(policy) == cfg and backup.read_bytes() == policy.read_bytes(),
            "policy changed",
        )
        cfg["protected"] = [item for item in cfg["protected"] if item != tid]
        cfg["managed"][tid] = [current, tag]
        tmp = backup.with_suffix(".tmp")
        with tmp.open("x", encoding="utf-8") as out:
            json.dump(cfg, out, ensure_ascii=False, indent=2)
            out.write("\n")
        require(
            policy.read_bytes() == backup.read_bytes() and not file.exists(),
            "stale policy or record",
        )
        tmp.replace(policy)
        return dict(adopted=True, section=tag, backup=backup.name)
    finally:
        lock.unlink()


def locks(prior):
    return prior[2] if prior and len(prior) > 2 else {}


def initial_title_locked(tid, source, name, current, rollout):
    """Treat seeded, edited and ambiguous names conservatively."""
    if current.lstrip().startswith(("[", "☆", "⭐", "【")) or (
        name and source != "user"
    ):
        return True
    if not name:
        return source != "user" and bool(current.strip())
    # Desktop does not label name provenance. Only infer a generated name
    # for the first index entry during the original, still-open user turn.
    try:
        import datetime
        import re

        with (home / "session_index.jsonl").open(encoding="utf-8") as fp:
            entries = [json.loads(line) for line in fp if tid in line]
        if (
            len(entries) != 1
            or entries[0]["id"] != tid
            or entries[0]["thread_name"] != name
        ):
            return True
        path = Path(str(rollout).removeprefix(chr(92) * 2 + "?" + chr(92))).resolve()
        if (
            not path.is_relative_to((home / "sessions").resolve())
            or tid not in path.name
        ):
            return True
        start = None
        with path.open(encoding="utf-8") as fp:
            for line in fp:
                if not any(
                    x in line for x in ("task_started", "task_complete", "turn_aborted")
                ):
                    continue
                event = json.loads(line)
                if event["type"] != "event_msg":
                    continue
                kind = event["payload"].get("type")
                if kind in ("task_complete", "turn_aborted"):
                    return True
                if kind == "task_started":
                    if start is not None:
                        return True
                    start = event["timestamp"]

        def parse(x):
            return datetime.datetime.fromisoformat(
                re.sub(r"\.(\d+)", lambda m: "." + m[1][:6].ljust(6, "0"), x).replace(
                    "Z", "+00:00"
                )
            )

        return not start or parse(entries[0]["updated_at"]) < parse(start)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return True


def first_token(tid, cfg, title, section, flags):
    values = [
        tid,
        cfg["sections"],
        flags,
        title if flags[0] == "1" else None,
        section if flags[1] == "1" else None,
    ]
    return (
        flags
        + "-"
        + hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()
    )


def explicit_title(tid, cfg, file, prior, actual, current, args):
    """Only called on explicit rename. Do not register a section change."""
    plan = args[0] == "rename-plan"
    require(len(args) == (2 if plan else 4), "invalid rename arguments")
    expected = args[1]
    original = current if plan else args[2]
    require(valid_title(expected), "invalid normalized title")
    require(
        original.startswith(("☆", "⭐")) == expected.startswith("☆ "),
        "priority changed",
    )
    payload = [tid, original, expected, actual, prior, cfg["sections"]]
    token = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    if plan:
        return dict(
            threadId=tid,
            title=current,
            renameTo=expected,
            section=actual,
            changed=current != expected,
            token=token,
        )
    require(current == expected and token == args[3], "rename changed or not confirmed")
    if prior and current != original:
        # Keep both explicit and inferred locks, including a divergent section.
        flags = dict(locks(prior))
        flags["title_locked"] = bool(flags.get("title_locked") or original != prior[0])
        updated = [current, prior[1], flags] + prior[3:]
        tmp = state / (tid + "." + uuid.uuid4().hex + ".tmp")
        try:
            tmp.write_text(json.dumps(updated, ensure_ascii=False), encoding="utf-8")
            require(
                read(state / "policy.json") == cfg
                and (read(file) if file.exists() else cfg["managed"].get(tid)) == prior,
                "stale baseline",
            )
            tmp.replace(file)
        finally:
            tmp.unlink(missing_ok=True)
    return dict(renamed=True, managed=bool(prior), section=actual)


def run():
    tid = os.environ.get("CODEX_THREAD_ID", "")
    require(str(uuid.UUID(tid)) == tid, "unknown thread")
    verify_home()
    cfg = read(state / "policy.json")
    args = sys.argv[1:]
    if args == ["check", "--auto"]:
        require(cfg["mode"] == "auto", "automatic mode disabled")
        # A deleted or edited trigger must not authorize a stale chat.
        from mode import plan, snapshot

        require(not (home / "AGENTS.override.md").exists(), "global override present")
        plan(cfg, "manual", snapshot(home / "AGENTS.md"))
        args = ["check"]
    if cfg["mode"] == "preview":
        require(not args or args == ["check"], "preview only")
    adopting = bool(args and args[0] in ("adopt-plan", "adopt-confirm"))
    require(tid not in cfg["pinned"] + cfg["protected"], "protected")
    row = (
        db("state_5.sqlite")
        .execute(
            """SELECT t.name,t.title,t.created_at_ms,t.thread_section_id,t.cwd,t.thread_source,t.rollout_path
        FROM threads t WHERE id=? AND archived=0 AND is_pinned=0 AND originator='Codex Desktop'
        AND thread_source IN ('user','agent_created_thread') AND agent_role IS NULL""",
            (tid,),
        )
        .fetchone()
    )
    # Some paginated Desktop chats lack thread_source. Only accept the live
    # top-level session, never infer this for bulk organization or auto-rename.
    if not row and os.environ.get("CODEX_SESSION_ID") == tid:
        try:
            row = (
                db("state_5.sqlite")
                .execute(
                    """SELECT name,title,created_at_ms,
                thread_section_id,cwd,thread_source,rollout_path FROM threads
                WHERE id=? AND archived=0 AND is_pinned=0 AND originator='Codex Desktop'
                AND thread_source IS NULL AND source='vscode' AND history_mode='paginated'
                AND length(trim(first_user_message))>0 AND agent_role IS NULL
                AND agent_path IS NULL AND agent_nickname IS NULL
                AND attached_thread_parent_id IS NULL""",
                    (tid,),
                )
                .fetchone()
            )
        except sqlite3.OperationalError:
            row = None
        if row:
            path = Path(
                (row[-1] or "").removeprefix(chr(92) * 2 + "?" + chr(92))
            ).resolve()
            require(
                path.is_relative_to((home / "sessions").resolve())
                and path.name.endswith(tid + ".jsonl")
                and path.is_file(),
                "unknown desktop session",
            )
    require(row, "not personal desktop user chat")
    name, title, created, section, cwd, source, rollout = row
    if WSL:
        actual = wsl_sections(db("state_5.sqlite"), cfg).get(section)
    else:
        actual = local_sections(db(".codex-global-state.sqlite"), cfg).get(section)
    require(not section or actual, "pinned or other section")
    file = state / (tid + ".json")
    prior = read(file) if file.exists() else cfg["managed"].get(tid)
    current = name or title or ""
    if adopting:
        return adopt(tid, cfg, file, current, actual, prior, args)
    require(
        prior is None or (isinstance(prior, list) and len(prior) >= 2),
        "invalid baseline",
    )
    if not prior:
        require(created >= cfg["since"], "existing or customized")
    if args and args[0] in ("rename-plan", "rename-confirm"):
        return explicit_title(tid, cfg, file, prior, actual, current, args)
    if args and args != ["check"]:
        require(
            args[0] == "record" and len(args) == (3 if prior else 4),
            "invalid command or missing plan",
        )
        expected, tag = args[1:3]
        require(
            actual == tag and current == expected and tag in cfg["sections"],
            "change not confirmed",
        )
        if prior:
            require(not locks(prior).get("section_locked"), "manual section")
            saved = [prior[0], actual] + prior[2:]
        else:
            token = args[3]
            flags = token[:2]
            require(
                flags in ("00", "01", "10", "11")
                and token == first_token(tid, cfg, current, actual, flags),
                "initial plan changed",
            )
            if flags[0] == "0":
                require(valid_title(current), "rename not confirmed")
            saved = [
                current,
                actual,
                dict(title_locked=flags[0] == "1", section_locked=flags[1] == "1"),
            ]
        tmp = state / (tid + "." + uuid.uuid4().hex + ".tmp")
        tmp.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
        if (
            read(state / "policy.json") != cfg
            or (read(file) if file.exists() else cfg["managed"].get(tid)) != prior
        ):
            tmp.unlink()
            raise ValueError("stale baseline")
        if prior:
            tmp.replace(file)
        else:
            # Windows rename refuses to replace a concurrently created record.
            if WSL:
                os.link(tmp, file)
                tmp.unlink()
            else:
                tmp.rename(file)
        return {"recorded": True}
    if prior:
        title_locked = bool(locks(prior).get("title_locked") or prior[0] != current)
        section_locked = bool(locks(prior).get("section_locked") or prior[1] != actual)
        if section_locked:
            return dict(
                skip="manual section",
                title_locked=title_locked,
                section_locked=True,
                section=actual,
            )
    else:
        title_locked = initial_title_locked(tid, source, name, current, rollout)
        section_locked = actual is not None
    result = dict(
        mode=cfg["mode"],
        projects=cfg.get("projects", {}),
        title_locked=title_locked,
        section_locked=section_locked,
        threadId=tid,
        cwd=cwd,
        title=current,
        section=actual,
        new=not prior,
        targets={} if section_locked else {k: v[0] for k, v in cfg["sections"].items()},
    )
    if not prior:
        flags = str(int(title_locked)) + str(int(section_locked))
        result.update(
            actions=dict(
                rename=not title_locked, assign_section=not section_locked, record=True
            ),
            token=first_token(tid, cfg, current, actual, flags),
        )
    if cfg["mode"] == "preview":
        result["preview"] = result.pop("actions", {})
        result.pop("token", None)
        result["actions"] = dict(rename=False, assign_section=False, record=False)
        result["targets"] = {}
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(report(run()), ensure_ascii=False))
    except Exception as exc:
        print(
            json.dumps(
                {"skip": str(exc) if type(exc) is ValueError else type(exc).__name__}
            )
        )
