"""Offline profile bootstrap. Does not change Desktop or read conversation text."""

import argparse
import json
import os
import re
import sys
import time
import uuid
from contextlib import closing
from pathlib import Path

import guard as api


def labels():
    return api.read(api.root / "templates/sections.json")


def plan_sections(entries):
    api.require(isinstance(entries, list), "expected section array")
    names = labels().values()
    found = {}
    for row in entries:
        api.require(isinstance(row, dict), "expected object")
        label = row.get("name")
        if label not in names:
            continue
        sid = row.get("sectionId")
        api.require(
            isinstance(sid, str)
            and sid.strip()
            and sid not in ("pinned", "chats", "projects", "agents"),
            "invalid ID",
        )
        api.require(
            label not in found and sid not in found.values(), "ambiguous section"
        )
        found[label] = sid
    return {"reuse": found, "missing": [n for n in names if n not in found]}


def build(entries, projects, since):
    plan = plan_sections(entries)
    api.require(not plan["missing"], "missing required sections")
    api.require(
        isinstance(projects, dict)
        and all(
            isinstance(key, str)
            and key
            and isinstance(value, str)
            and re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,15}", value)
            for key, value in projects.items()
        ),
        "invalid project mapping",
    )
    sections = {key: [plan["reuse"][name], name] for key, name in labels().items()}
    return dict(
        schema=1,
        hostId=api.host_id,
        home=str(api.home),
        mode="manual",
        since=since,
        sections=sections,
        projects=projects,
        protected=[],
        pinned=[],
        managed={},
    )


def validate_schema():
    api.verify_home()
    with closing(api.db("state_5.sqlite")) as conn:
        conn.execute(
            "SELECT id,name,title,created_at_ms,thread_section_id,cwd,thread_source,rollout_path,archived,is_pinned,agent_role,originator FROM threads LIMIT 0"
        )
        if api.WSL:
            conn.execute("SELECT id,name FROM thread_sections LIMIT 0")
    if not api.WSL:
        with closing(api.db(".codex-global-state.sqlite")) as conn:
            conn.execute("SELECT key,value FROM settings LIMIT 0")


def verify_mapping(cfg):
    if api.WSL:
        with closing(api.db("state_5.sqlite")) as conn:
            api.wsl_sections(conn, cfg)
    else:
        with closing(api.db(".codex-global-state.sqlite")) as conn:
            api.local_sections(conn, cfg)


def setup(entries, projects):
    validate_schema()
    target = api.state / "policy.json"
    cfg = build(entries, projects, time.time_ns() // 1000000)
    verify_mapping(cfg)
    api.state.mkdir(mode=0o700, exist_ok=True)
    if target.exists():
        old = api.read(target)
        api.require(
            all(old[k] == cfg[k] for k in ("sections", "projects")),
            "existing configuration differs; not overwritten",
        )
        return "unchanged"
    tmp = api.state / (uuid.uuid4().hex + ".tmp")
    try:
        with tmp.open("x", encoding="utf8") as out:
            json.dump(cfg, out, ensure_ascii=False, indent=2)
        os.link(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return "initialized"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--apply", action="store_true", help="read section list from stdin"
    )
    parser.add_argument("--projects", type=Path)
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args()
    if args.plan:
        api.require(not args.apply, "choose plan or apply")
        validate_schema()
        plan = plan_sections(json.load(sys.stdin))
        target = api.state / "policy.json"
        if target.exists():
            existing = api.read(target)
            api.require(
                all(
                    plan["reuse"].get(name) == sid
                    for sid, name in existing["sections"].values()
                ),
                "existing mapping differs; no creation",
            )
        print(json.dumps(plan, ensure_ascii=False))
        return
    if args.apply:
        status = setup(
            json.load(sys.stdin), api.read(args.projects) if args.projects else {}
        )
    else:
        validate_schema()
        status = "not initialized"
        if (api.state / "policy.json").exists():
            verify_mapping(api.read(api.state / "policy.json"))
            status = "ready"
    print(
        json.dumps(
            dict(status=status, hostId=api.host_id, sections=labels()),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(
            json.dumps(
                dict(error=str(exc) if type(exc) is ValueError else type(exc).__name__)
            )
        )
        sys.exit(1)
