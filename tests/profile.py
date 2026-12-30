"""Install into an isolated home and drive the installed scripts as subprocesses."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid
from contextlib import closing
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class Profile(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="session test ")
        self.addCleanup(temp.cleanup)
        self.user = Path(temp.name).resolve() / "demo user"
        self.home = self.user / ".codex"
        self.home.mkdir(parents=True)
        self.env = dict(
            os.environ,
            HOME=str(self.user),
            USERPROFILE=str(self.user),
            CODEX_HOME=str(self.home),
            CODEX_THREAD_ID=str(uuid.uuid4()),
        )
        self.skills = self.user / ".agents/skills/codex-session-manager"
        self.policy = self.home / "codex-session-manager/policy.json"
        self.agents = self.home / "AGENTS.md"
        self.invoke(REPO / "install.py")
        self.assertFalse(self.skills.exists())
        self.invoke(REPO / "install.py", "--apply")
        self.invoke(REPO / "install.py", "--apply", fail=True)
        self.labels = json.loads(
            (self.skills / "templates/sections.json").read_text(encoding="utf8")
        )
        self.entries = [
            dict(sectionId="sample-" + tag, name=name)
            for tag, name in self.labels.items()
        ]
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db:
            db.execute(
                "create table threads(id,name,title,created_at_ms,thread_section_id,cwd,thread_source,rollout_path,archived,is_pinned,agent_role,originator)"
            )
            db.execute(
                "insert into threads values(?,null,'example',9999999999999,null,'demo','user','',0,0,null,'Codex Desktop')",
                (self.env["CODEX_THREAD_ID"],),
            )
            db.execute("create table thread_sections(id,name)")
            db.commit()
        self.sync(self.entries[:3])

    def invoke(self, script, *args, entries=None, fail=False):
        command = [
            sys.executable,
            "-X",
            "utf8",
            "-B",
            str(self.skills / "scripts" / script),
            *args,
        ]
        proc = subprocess.run(
            command,
            cwd=self.user,
            env=self.env,
            input=json.dumps(entries),
            capture_output=True,
            text=True,
            encoding="utf8",
            timeout=15,
        )
        self.assertEqual(proc.returncode != 0, fail, proc.stdout + proc.stderr)
        if str(script).endswith("install.py"):
            return
        return json.loads(proc.stdout)

    def sync(self, rows):
        with closing(sqlite3.connect(self.home / ".codex-global-state.sqlite")) as db:
            db.execute(
                "create table if not exists settings(key text primary key,value)"
            )
            data = [
                dict(
                    id=x["sectionId"], name=x["name"], hostSectionIds={"local": str(i)}
                )
                for i, x in enumerate(rows)
            ]
            db.execute(
                "insert or replace into settings values(?,?)",
                (
                    "sidebar-custom-sections-v3",
                    json.dumps({"demo": {"sections": data}}),
                ),
            )
            db.commit()

    def initialize(self):
        rows = self.entries[:3] + [dict(sectionId="extra", name="Personal")]
        report = self.invoke("initialize.py", "--plan", entries=rows)
        self.assertEqual(len(report["reuse"]), 3)
        self.assertEqual(report["missing"], [x["name"] for x in self.entries[3:]])
        self.invoke("initialize.py", "--plan", entries=rows + rows[:1], fail=True)
        self.invoke("initialize.py", "--apply", entries=rows, fail=True)
        self.assertFalse(self.policy.exists())
        # Mock only the Desktop creation step, retaining previously assigned IDs.
        rows.extend(self.entries[3:])
        self.sync(rows)
        self.assertEqual(
            self.invoke("initialize.py", "--apply", entries=rows)["status"],
            "initialized",
        )
        self.assertEqual(
            self.invoke("initialize.py", "--plan", entries=rows)["missing"], []
        )
        self.assertEqual(
            self.invoke("initialize.py", "--apply", entries=rows)["status"], "unchanged"
        )
        self.invoke("initialize.py", "--plan", entries=rows[1:], fail=True)
        self.assertEqual(self.invoke("mode.py")["mode"], "manual")

    def test_modes(self):
        self.initialize()
        self.assertIn("skip", self.invoke("guard.py", "check", "--auto"))
        self.invoke("mode.py", "auto")
        self.assertFalse(self.agents.exists())
        self.invoke("mode.py", "auto", "--apply")
        self.assertTrue(self.invoke("guard.py", "check", "--auto")["new"])
        self.assertFalse(self.invoke("mode.py", "auto", "--apply")["applied"])
        self.invoke("mode.py", "preview", "--apply")
        self.assertFalse(self.agents.exists())
        before = self.policy.read_bytes()
        view = self.invoke("guard.py", "check")
        self.assertFalse(any(view["actions"].values()))
        self.assertNotIn("token", view)
        for cmd in (
            "record",
            "rename-plan",
            "adopt-plan",
            "rename-confirm",
            "adopt-confirm",
            "check",
        ):
            self.assertIn("skip", self.invoke("guard.py", cmd, "--auto"))
        self.assertEqual(self.invoke("organize.py", "plan")["targets"], {})
        self.invoke("organize.py", "record", "id", "active", "review", "x", fail=True)
        self.assertEqual(before, self.policy.read_bytes())
        self.invoke("mode.py", "manual", "--apply")
        self.assertTrue(self.invoke("guard.py", "check")["actions"]["rename"])
        self.assertFalse(self.agents.exists())

    def test_rollback(self):
        self.initialize()
        # Fail only the policy replacement after the instruction update.
        self.agents.write_bytes(b"unchanged")
        script = """
from unittest.mock import patch
import mode
real=mode.replace
def fail(path,before,after):
    if path.name=="policy.json":raise OSError("simulated")
    return real(path,before,after)
with patch.object(mode,"replace",fail):
    try:mode.switch("auto",True)
    except OSError:pass
    else:raise AssertionError()
"""
        subprocess.run(
            [sys.executable, "-B", "-c", script],
            cwd=self.skills / "scripts",
            env=self.env,
            check=True,
        )
        self.assertEqual(self.agents.read_bytes(), b"unchanged")
        self.assertEqual(self.invoke("mode.py")["mode"], "manual")

    def test_link(self):
        self.initialize()
        neighbor = self.home / "other.md"
        neighbor.write_bytes(b"protected")
        os.link(neighbor, self.agents)
        self.invoke("mode.py", "auto", "--apply", fail=True)
        self.assertEqual(neighbor.read_bytes(), b"protected")

    @unittest.skipUnless(
        os.environ.get("CSM_TEST_CLI") and shutil.which("codex"),
        "optional local Codex CLI",
    )
    def test_prompt(self):
        self.initialize()

        def rendered():
            result = subprocess.run(
                [shutil.which("codex"), "debug", "prompt-input"],
                env=self.env,
                cwd=self.user,
                capture_output=True,
                encoding="utf8",
                timeout=25,
                check=True,
            )
            return "guard.py check --auto" in result.stdout

        self.assertFalse(rendered())
        self.invoke("mode.py", "auto", "--apply")
        self.assertTrue(rendered())
        self.invoke("mode.py", "manual", "--apply")
        self.assertFalse(rendered())

    def test_preservation(self):
        self.initialize()
        for data in (b"", b"plain", b"original\n", b"\xef\xbb\xbf# text\r\nmore"):
            self.agents.write_bytes(data)
            self.invoke("mode.py", "auto", "--apply")
            self.invoke("mode.py", "manual", "--apply")
            self.assertEqual(data, self.agents.read_bytes())
        self.agents.write_bytes(b"first\n")
        self.invoke("mode.py", "auto", "--apply")
        text = self.agents.read_bytes()
        self.agents.write_bytes(text + b"last\n")
        self.invoke("mode.py", "manual", "--apply")
        self.assertEqual(self.agents.read_bytes(), b"first\nlast\n")
        self.invoke("mode.py", "auto", "--apply")
        changed = self.agents.read_bytes().replace(b"guard.py", b"edited")
        self.agents.write_bytes(changed)
        self.assertIn("skip", self.invoke("guard.py", "check", "--auto"))
        self.invoke("mode.py", "manual", "--apply", fail=True)
        self.assertEqual(changed, self.agents.read_bytes())

    def test_conflicts(self):
        self.initialize()
        for data in (
            b"<!-- codex-session-manager:start -->",
            b"\xff\xfe",
            b"use codex-session-manager",
        ):
            self.agents.write_bytes(data)
            self.invoke("mode.py", "auto", "--apply", fail=True)
            self.assertEqual(data, self.agents.read_bytes())
        self.agents.unlink()
        (self.home / "AGENTS.override.md").touch()
        self.invoke("mode.py", "auto", "--apply", fail=True)
        self.assertFalse(self.agents.exists())


if __name__ == "__main__":
    unittest.main()
