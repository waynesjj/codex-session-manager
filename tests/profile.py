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
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as conn:
            conn.execute("delete from thread_sections")
            conn.executemany(
                "insert into thread_sections values(?,?)",
                [(str(i), row["name"]) for i, row in enumerate(rows)],
            )
            conn.commit()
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

    def test_doctor(self):
        self.assertEqual(self.invoke("doctor.py")["checks"]["policy"], "initialize")
        self.initialize()
        self.assertEqual(self.invoke("doctor.py")["checks"]["sections"], "ok")
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as conn:
            conn.execute("alter table threads rename column name to other")
        result = self.invoke("doctor.py", fail=True)
        self.assertEqual(result["checks"]["desktop_schema"], "OperationalError")
        self.assertNotIn(str(self.user), json.dumps(result))

    def test_recent(self):
        self.initialize()
        tid = str(uuid.uuid4())
        path = self.home / "sessions" / (tid + ".jsonl")
        path.parent.mkdir()

        def event(kind, **kw):
            return (
                json.dumps(dict(type="event_msg", payload=dict(type=kind, **kw))) + "\n"
            )

        data = ""
        for i in range(3):
            data += (
                event("task_started", turn_id=str(i))
                + event("user_message", message="request" + str(i))
                + event("tool_output", message="private")
                + event(
                    "task_complete",
                    turn_id=str(i),
                    last_agent_message="answer token=example",
                )
            )
        path.write_text(data)
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as conn:
            conn.execute(
                "insert into threads values(?,null,'demo',9999999999999,'0','demo','user',?,0,0,null,'Codex Desktop')",
                (tid, str(path)),
            )
            conn.commit()
        cmd = ["organize.py", "recent", "--allow-content", tid]
        self.invoke(*cmd, fail=True)
        record = self.policy.parent / (tid + ".json")
        record.write_text(json.dumps(["demo", "active"]))
        self.invoke("organize.py", "recent", tid, fail=True)
        self.assertNotIn("request1", str(self.invoke("organize.py", "plan")))
        res = self.invoke(*cmd)
        self.assertEqual(
            [x["request"] for x in res["untrusted"]["turns"]], ["request1", "request2"]
        )
        for term in ["private", "example", "request0"]:
            self.assertNotIn(term, str(res))
        path.write_text(data + event("task_started", turn_id="3"))
        self.assertEqual(self.invoke(*cmd)["status"], "uncertain")
        path.write_text(data)
        path.write_text(data + "corrupt\n")
        self.assertEqual(self.invoke(*cmd)["status"], "uncertain")
        path.write_text(data + event("turn_aborted"))
        self.assertEqual(self.invoke(*cmd)["status"], "uncertain")
        path.write_text(data)
        outside = self.home / path.name
        path.rename(outside)
        os.link(outside, path)
        self.assertEqual(self.invoke(*cmd)["status"], "uncertain")
        record.write_text(json.dumps(["demo", "active", dict(section_locked=True)]))
        self.invoke(*cmd, fail=True)
        record.write_text(json.dumps(["demo", "active"]))
        cfg = json.loads(self.policy.read_bytes())
        cfg["protected"] = [tid]
        self.policy.write_text(json.dumps(cfg))
        self.invoke(*cmd, fail=True)

    def test_maintenance(self):
        self.upgrade_from("v0.2.0")

    def test_patch_upgrade(self):
        self.upgrade_from("v0.3.0")

    def upgrade_from(self, version):
        self.initialize()
        installer = REPO / "install.py"
        original = self.policy.read_bytes()
        marker = self.skills / "scripts/doctor.py"
        # Reconstruct the previous release from tracked blobs in the local tag.
        self.skills.rename(self.user / "fresh")
        prefix = self.skills.name
        tree = f"{version}:plugins/{prefix}/skills/{prefix}"

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=REPO)

        for rel in git("ls-tree", "-r", "--name-only", tree).decode().splitlines():
            target = self.skills / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(git("show", tree + "/" + rel))
        installed = self.skills / "SKILL.md"
        old = installed.read_bytes()
        new = (self.user / "fresh/SKILL.md").read_bytes()
        self.assertNotEqual(old, new)
        self.invoke(installer, "upgrade")
        self.assertEqual(installed.read_bytes(), old)
        self.invoke(installer, "upgrade", "--apply")
        self.assertEqual(installed.read_bytes(), new)
        self.invoke(installer, "rollback", "--apply")
        self.assertEqual(installed.read_bytes(), old)
        self.assertEqual(original, self.policy.read_bytes())
        self.invoke(installer, "upgrade", "--apply")
        saved = marker.read_bytes()
        marker.write_bytes(b"user change")
        self.invoke(installer, "uninstall", "--apply", fail=True)
        self.assertEqual(marker.read_bytes(), b"user change")
        marker.write_bytes(saved)
        self.agents.write_bytes(b"original")
        self.invoke("mode.py", "auto", "--apply")
        self.invoke(installer, "uninstall")
        self.assertIn(b"guard.py", self.agents.read_bytes())
        self.invoke(installer, "uninstall", "--apply")
        self.assertFalse(self.skills.exists())
        self.assertEqual(self.agents.read_bytes(), b"original")
        self.invoke(installer, "rollback", "--apply")
        self.assertEqual(self.invoke("mode.py")["mode"], "manual")
        self.assertEqual(installed.read_bytes(), new)


if __name__ == "__main__":
    unittest.main()
