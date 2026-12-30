"""Exercise setup and installation with synthetic stores on either OS."""

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install

sys.path.insert(0, str(install.SOURCE / "scripts"))
import guard
import initialize


class Bootstrap(unittest.TestCase):
    def test_install(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td).resolve()
            self.assertFalse(install.install(home).exists())
            dest = install.install(home, True)
            self.assertTrue((dest / "SKILL.md").exists())
            self.assertFalse((home / ".codex").exists())
            with self.assertRaises(FileExistsError):
                install.install(home, True)

    def test_existing_legacy(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td).resolve()
            (home / ".codex/skills" / install.NAME).mkdir(parents=True)
            with self.assertRaises(FileExistsError):
                install.install(home, True)

    def test_config(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td).resolve()
            state = home / "codex-session-manager"
            self.assertEqual(len(initialize.labels()), 9)
            entries = [
                dict(sectionId=tag, name=name)
                for tag, name in initialize.labels().items()
            ]
            with (
                patch.multiple(
                    guard, home=home, state=state, WSL=False, host_id="local"
                ),
                patch.dict(os.environ, CODEX_HOME=str(home)),
                patch.object(sys, "platform", "win32"),
            ):
                with closing(sqlite3.connect(home / "state_5.sqlite")) as c:
                    c.execute(
                        "create table threads(id,name,title,created_at_ms,thread_section_id,cwd,thread_source,rollout_path,archived,is_pinned,agent_role,originator)"
                    )
                with closing(sqlite3.connect(home / ".codex-global-state.sqlite")) as c:
                    c.execute("create table settings(key,value)")
                    c.execute(
                        "insert into settings values(?,?)",
                        (
                            "sidebar-custom-sections-v3",
                            json.dumps(
                                {
                                    "a": {
                                        "sections": [
                                            dict(
                                                id=x["sectionId"],
                                                name=x["name"],
                                                hostSectionIds={
                                                    "local": "test-" + x["sectionId"]
                                                },
                                            )
                                            for x in entries
                                        ]
                                    }
                                }
                            ),
                        ),
                    )
                    c.commit()
                for bad in [entries[:-1], entries + entries[:1]]:
                    with self.assertRaises(ValueError):
                        initialize.setup(bad, {})
                self.assertFalse(state.exists())
                self.assertEqual(initialize.setup(entries, {}), "initialized")
                policy = state / "policy.json"
                original = policy.read_bytes()
                self.assertEqual(initialize.setup(entries, {}), "unchanged")
                with self.assertRaises(ValueError):
                    initialize.setup(entries, {"sample": "APP"})
                with patch.object(guard, "host_id", "remote-wsl:Another"):
                    with self.assertRaises(ValueError):
                        guard.read(policy)
                self.assertEqual(policy.read_bytes(), original)
                self.assertFalse(guard.read(policy)["managed"])


if __name__ == "__main__":
    unittest.main()
