"""Compatibility probes. Do not print paths, titles or account identifiers."""

import json
import sys

import guard
import initialize
import mode


def diagnose():
    checks = {}

    def check(name, probe):
        try:
            probe()
            checks[name] = "ok"
            return True
        except Exception as exc:
            checks[name] = type(exc).__name__
            return False

    if not check("platform_profile", guard.verify_home):
        return checks
    if not check("desktop_schema", initialize.validate_schema):
        return checks
    path = guard.state / "policy.json"
    if not path.exists():
        checks["policy"] = "initialize"
        return checks
    if not check("policy", lambda: guard.read(path)):
        return checks
    cfg = guard.read(path)
    check("sections", lambda: initialize.verify_mapping(cfg))
    if cfg["mode"] == "auto":
        check("automatic_instructions", lambda: mode.switch("auto"))
    return checks


if __name__ == "__main__":
    checks = diagnose()
    print(
        json.dumps(
            dict(
                checks=checks,
                manual_check=[
                    "list_threads",
                    "move_thread_to_sidebar_section",
                    "set_thread_title",
                    "create_sidebar_section",
                ],
            )
        )
    )
    sys.exit(any(x not in ("ok", "initialize") for x in checks.values()))
