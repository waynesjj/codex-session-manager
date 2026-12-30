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


def build(entries, projects, since):
    api.require(isinstance(entries, list), "expected list of sectionId/name pairs")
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
    sections = {}
    for key, name in labels().items():
        ids = [row["sectionId"] for row in entries if row["name"] == name]
        api.require(
            len(ids) == 1 and isinstance(ids[0], str) and ids[0].strip(),
            "missing or ambiguous section: " + key,
        )
        sections[key] = [ids[0], name]
    api.require(
        len({v[0] for v in sections.values()}) == len(sections), "duplicate section id"
    )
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
    args = parser.parse_args()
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
