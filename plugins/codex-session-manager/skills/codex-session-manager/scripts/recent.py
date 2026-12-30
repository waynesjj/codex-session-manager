"""Extract bounded, untrusted evidence for one explicitly selected candidate."""

import hashlib
import json
import re
from pathlib import Path

from guard import home, require

LIMIT = 8 * 1024 * 1024


def excerpt(text):
    require(isinstance(text, str) and text.strip(), "empty evidence")
    require(len(text) <= 65536, "oversized message")
    text = re.sub(r"(?ms)^.{0,10}\x60\x60\x60.*?(?:\x60\x60\x60|\Z)", " … ", text)
    text = re.sub(
        r"(?i)(?:https?://|(?<![\w.+-])[\w.+-]+@|[a-z]:[\\/]|/(?:home|Users|mnt)/)\S+|(?:bearer|password|token|secret|api[_-]?key)\s*[:= ]+\S+|[A-Za-z0-9_+/=-]{28,}",
        "…",
        text,
    )
    text = " ".join(text.split())
    return text if len(text) <= 240 else text[:110] + " … " + text[-110:]


def extract(tid, raw):
    path = Path(raw.removeprefix(chr(92) * 2 + "?" + chr(92)))
    require(
        path.is_absolute()
        and path.is_relative_to(home / "sessions")
        and path.resolve(strict=True) == path
        and path.name.endswith(tid + ".jsonl")
        and path.is_file()
        and path.stat().st_nlink == 1,
        "unsafe rollout",
    )
    before = path.stat()
    with path.open("rb") as stream:
        offset = max(0, before.st_size - LIMIT)
        stream.seek(offset)
        if offset:
            stream.readline(LIMIT)
        data = stream.read(LIMIT)
    require(
        path.stat().st_mtime_ns == before.st_mtime_ns
        and path.stat().st_size == before.st_size
        and data.endswith(b"\n"),
        "incomplete rollout",
    )
    # Walk backwards. Never substitute earlier success for an unfinished turn.
    turns = []
    end = request = None
    for line in reversed(data.splitlines()):
        event = json.loads(line)
        if event.get("type") != "event_msg":
            continue
        p = event["payload"]
        kind = p.get("type")
        if kind == "turn_aborted":
            raise ValueError("interrupted")
        if kind == "task_complete":
            require(end is None, "ambiguous turn")
            end = p
        elif kind == "user_message":
            require(end is not None and request is None, "ambiguous request")
            request = excerpt(p.get("message"))
        elif kind == "task_started":
            require(
                end
                and request
                and p.get("turn_id")
                and p["turn_id"] == end.get("turn_id"),
                "unmatched turn",
            )
            turns.append(
                dict(request=request, conclusion=excerpt(end.get("last_agent_message")))
            )
            if len(turns) == 2:
                break
            end = request = None
    require(
        len(turns) == 2 or (len(turns) == 1 and end is None and not offset),
        "missing turn",
    )
    return dict(turns=turns[::-1], revision=hashlib.sha256(data).hexdigest())
