"""Explicit personal Desktop cleanup. No client writes. Use -B."""

import hashlib
import json
import os
import re
import sys
import uuid

from guard import (
    WSL,
    db,
    home,
    local_sections,
    locks,
    read,
    report,
    require,
    verify_home,
    wsl_sections,
)

tasks = set("active decision review backlog paused completed".split())


def inspect(record=None, recent=None):
    current = os.environ.get("CODEX_THREAD_ID", "")
    require(str(uuid.UUID(current)) == current, "invalid session")
    verify_home()
    state = home / "codex-session-manager"
    cfg = read(state / "policy.json")
    require(not record or cfg["mode"] != "preview", "preview only")
    blocked = set(cfg["protected"] + cfg["pinned"])
    conn = db("state_5.sqlite")
    query = """SELECT id, name, title, thread_section_id FROM threads WHERE archived=0
      AND is_pinned=0 AND originator='Codex Desktop' AND thread_source IN ('user','agent_created_thread')
      AND agent_role IS NULL"""
    require(
        current not in blocked
        and conn.execute(query + " AND id=?", (current,)).fetchone(),
        "invalid session",
    )
    if WSL:
        mapping = wsl_sections(conn, cfg)
    else:
        mapping = local_sections(db(".codex-global-state.sqlite"), cfg)
    candidates = []
    unmanaged = []
    for tid, name, title, section in conn.execute(query):
        if (
            tid in blocked
            or tid == current
            or (recent and tid != recent)
            or (record and tid != record[0])
        ):
            continue
        if not re.fullmatch("[a-f0-9-]{36}", tid):
            continue
        f = state / (tid + ".json")
        prior = read(f) if f.exists() else cfg["managed"].get(tid)
        actual = mapping.get(section)
        display = name or title or ""
        if any(
            re.search(r"SMK-\d+|\[TEST\]", text, re.I)
            for text in (display, prior[0] if prior else "")
        ):
            continue
        if not prior:
            # Discovery only. Never issue a move token for a chat without a baseline.
            if (
                not record
                and display.strip()
                and not f.exists()
                and tid not in cfg["managed"]
            ):
                (created,) = conn.execute(
                    "SELECT created_at_ms FROM threads WHERE id=?", (tid,)
                ).fetchone()
                if (
                    created is not None
                    and created >= cfg["since"]
                    and (not section or actual in tasks)
                ):
                    unmanaged.append(
                        dict(
                            id=tid,
                            title=display,
                            section=actual,
                            section_locked=bool(section),
                        )
                    )
            continue
        if (
            locks(prior).get("section_locked")
            or prior[1] not in tasks
            or actual not in tasks
        ):
            continue
        stamp = hashlib.sha256(
            json.dumps([tid, display, prior, cfg["sections"]]).encode()
        ).hexdigest()
        if record:
            _, before, after, token = record
            require(
                stamp == token
                and before == prior[1]
                and before != after
                and actual == after,
                "stale move",
            )
            temp = f.with_suffix("." + uuid.uuid4().hex + ".tmp")
            with temp.open("x", encoding="utf-8") as out:
                json.dump([prior[0], after] + prior[2:], out, ensure_ascii=False)
            if (
                read(state / "policy.json") != cfg
                or (read(f) if f.exists() else cfg["managed"].get(tid)) != prior
            ):
                temp.unlink()
                raise ValueError("stale policy or record")
            temp.replace(f)
            return {"recorded": True}
        if actual == prior[1]:
            candidates.append(dict(id=tid, title=display, section=actual, token=stamp))
    require(not record, "ineligible")
    if recent:
        from recent import extract

        require(len(candidates) == 1, "ineligible")
        (path,) = conn.execute(
            "SELECT rollout_path FROM threads WHERE id=?", (recent,)
        ).fetchone()
        try:
            evidence = extract(recent, path)
        except Exception:
            return {"id": recent, "status": "uncertain"}
        return dict(id=recent, mode=cfg["mode"], untrusted=evidence)

    if cfg["mode"] == "preview":
        for candidate in candidates:
            candidate.pop("token", None)
    return {
        "mode": cfg["mode"],
        "targets": {}
        if cfg["mode"] == "preview"
        else {k: v[0] for k, v in cfg["sections"].items() if k in tasks},
        "candidates": candidates,
        "unmanaged": unmanaged,
    }


if __name__ == "__main__":
    try:
        args = sys.argv[1:]
        require(
            args == ["plan"]
            or (len(args) == 3 and args[:2] == ["recent", "--allow-content"])
            or (len(args) == 5 and args[0] == "record"),
            "plan | recent --allow-content ID | record ID FROM TO TOKEN",
        )
        print(
            json.dumps(
                report(
                    inspect(recent=args[2])
                    if args[0] == "recent"
                    else inspect(args[1:])
                ),
                ensure_ascii=False,
            )
        )
    except Exception as exc:
        print(
            json.dumps(
                {"error": str(exc) if type(exc) is ValueError else type(exc).__name__}
            )
        )
        sys.exit(1)
