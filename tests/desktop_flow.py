"""Real installed guard and isolated stores. No model or live Desktop mutations."""

import json
import os
import profile as fixture
import shutil
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing

# A synthetic planner supplies expected outputs. No intent inference here.
CASES = [
    (
        "商品列表翻到第二页会重复显示上一页的商品，帮我定位原因。",
        "[SHOP] 商品列表翻页重复",
        "active",
    ),
    (
        "周报按自然周还是滚动七天统计？比较两种口径，等我决定后再实施。",
        "[DATA] 周报统计口径选择",
        "decision",
    ),
    (
        "下个迭代才开始做借阅到期提醒，先记下这个需求，今天不用实现。",
        "[BOOK] 借阅到期提醒",
        "backlog",
    ),
]


class Flow(unittest.TestCase):
    def setUp(self):
        self.p = fixture.Profile()
        self.addCleanup(self.p.doCleanups)
        self.p.setUp()
        self.p.initialize()
        self.invoke = self.p.invoke
        self.path = self.p.home / "state_5.sqlite"
        self.assertTrue(self.path.resolve().is_relative_to(self.p.user))
        self.tid = self.p.env["CODEX_THREAD_ID"]
        self.record = self.p.policy.parent / (self.tid + ".json")
        self.invoke("mode.py", "auto", "--apply")
        self.start(CASES[0])

    def update(self, sql, *params):
        # The only writer representing the synthetic desktop.
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(
                db.execute(
                    "update threads set " + sql + " where id=?", (*params, self.tid)
                ).rowcount,
                1,
            )
            db.commit()

    def start(self, case):
        self.prompt, self.title, self.tag = case
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            [(self.section,)] = db.execute(
                "select id from thread_sections where name=?",
                (self.p.labels[self.tag],),
            ).fetchall()
        self.update("title=?", self.prompt)

    def readback(self):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            return db.execute(
                "select coalesce(name,title),thread_section_id from threads where id=?",
                (self.tid,),
            ).fetchone()

    def check(self):
        return self.invoke("guard.py", "check", "--auto")

    def plan(self):
        p = self.check()
        self.assertTrue(p["new"])
        self.assertEqual(p["threadId"], self.tid)
        self.assertEqual(p["targets"][self.tag], "sample-" + self.tag)
        self.assertEqual(p["title"], self.prompt)
        self.assertTrue(
            all(p["actions"][k] for k in ["rename", "assign_section", "record"])
        )
        return p["token"]

    def confirm(self, token):
        return self.invoke("guard.py", "record", self.title, self.tag, token)

    def verify(self, token):
        self.assertEqual(self.readback(), (self.title, self.section))
        self.assertNotIn("skip", self.confirm(token))
        self.assertEqual(
            json.loads(self.record.read_bytes()),
            [self.title, self.tag, {"title_locked": False, "section_locked": False}],
        )
        p = self.check()
        self.assertFalse(p["new"])
        self.assertEqual((p["title"], p["section"]), (self.title, self.tag))
        self.assertNotIn("token", p)
        saved = self.record.read_bytes()
        self.assertIn("skip", self.confirm(token))
        self.assertEqual(saved, self.record.read_bytes())

    def success(self, case):
        self.start(case)
        token = self.plan()
        self.update("name=?", self.title)
        self.assertEqual(self.readback(), (self.title, None))
        self.update("thread_section_id=?", self.section)
        self.verify(token)

    def test_active(self):
        self.success(CASES[0])

    def test_decision(self):
        self.success(CASES[1])

    def test_backlog(self):
        self.success(CASES[2])

    def test_false_success_and_move_failure(self):
        token = self.plan()
        # Acknowledgement without data change, then only rename applied.
        for title in [self.prompt, self.title]:
            if title == self.title:
                self.update("name=?", title)
            self.assertEqual(self.readback(), (title, None))
            self.assertEqual(self.confirm(token)["skip"], "change not confirmed")
            self.assertFalse(self.record.exists())
        retry = self.check()
        self.assertFalse(retry["actions"]["rename"])
        self.assertTrue(retry["actions"]["assign_section"])
        self.update("thread_section_id=?", self.section)
        self.verify(token)

    def test_interruption_after_both_writes(self):
        token = self.plan()
        self.update("name=?,thread_section_id=?", self.title, self.section)
        self.assertFalse(self.record.exists())
        retry = self.check()
        self.assertTrue(retry["new"])
        self.assertTrue(retry["section_locked"] and retry["title_locked"])
        # In-turn recovery only: same unchanged observations, original plan.
        self.verify(token)

    def test_wrong_section(self):
        token = self.plan()
        self.update("name=?,thread_section_id=?", self.title, "unmapped")
        self.assertEqual(self.confirm(token)["skip"], "pinned or other section")
        self.assertFalse(self.record.exists())

    def test_record_io_failure(self):
        token = self.plan()
        self.update("name=?,thread_section_id=?", self.title, self.section)
        # Inject failure only into the isolated record process.
        script = """import runpy,sys
from unittest.mock import patch
sys.argv[0]="guard.py"
with patch("pathlib.Path.write_text",side_effect=PermissionError):
    runpy.run_path("guard.py",run_name="__main__")
"""
        result = subprocess.run(
            [
                sys.executable,
                "-X",
                "utf8",
                "-B",
                "-c",
                script,
                "record",
                self.title,
                self.tag,
                token,
            ],
            cwd=self.p.skills / "scripts",
            env=self.p.env,
            capture_output=True,
            check=True,
            timeout=15,
        )
        self.assertEqual(json.loads(result.stdout), {"skip": "PermissionError"})
        self.assertFalse(self.record.exists())
        self.assertEqual(self.check()["mode"], "auto")
        self.verify(token)

    def test_lost_plan(self):
        self.plan()
        self.update("name=?,thread_section_id=?", self.title, self.section)
        fresh = self.check()
        self.assertFalse(fresh["actions"]["rename"])
        self.assertFalse(fresh["actions"]["assign_section"])
        self.assertFalse(self.record.exists())

    def test_stale_and_user_change(self):
        token = self.plan()
        self.update("name=?,thread_section_id=?", self.title, self.section)
        self.assertEqual(self.confirm("00-invalid")["skip"], "initial plan changed")
        self.update("name='custom'")
        self.assertIn("skip", self.confirm(token))
        self.update("is_pinned=1")
        self.assertIn("skip", self.check())
        self.assertFalse(self.record.exists())

    def test_disable_and_origin(self):
        self.update("originator='cli'")
        self.assertIn("skip", self.check())
        self.update("originator='Codex Desktop'")
        self.plan()
        self.invoke("mode.py", "manual", "--apply")
        self.assertIn("skip", self.check())
        self.assertFalse(self.record.exists())

    @unittest.skipUnless(
        os.getenv("CSM_TEST_CLI") and shutil.which("codex"), "optional CLI renderer"
    )
    def test_first_turn_input(self):
        env = {
            k: v
            for k, v in self.p.env.items()
            if k.upper()
            in "SYSTEMROOT WINDIR SYSTEMDRIVE COMSPEC PATH PATHEXT HOME USERPROFILE CODEX_HOME WSL_DISTRO_NAME".split()
        }
        for key in ("TEMP", "TMP", "APPDATA", "LOCALAPPDATA"):
            env[key] = str(self.p.user)
        for mode in ("auto", "manual", "preview"):
            if mode != "auto":
                self.invoke("mode.py", mode, "--apply")
            for prompt, _, _ in CASES:
                self.assertNotRegex(prompt, r"(?i)skill|codex|聊天|会话|分区|命名")
                result = subprocess.run(
                    [shutil.which("codex"), "debug", "prompt-input", prompt],
                    cwd=self.p.user,
                    env=env,
                    capture_output=True,
                    encoding="utf8",
                    timeout=30,
                    check=True,
                )
                items = json.loads(result.stdout)
                self.assertEqual(items[-1]["content"][0]["text"], prompt)
                self.assertEqual(
                    str(items[:-1]).count("guard.py check --auto"), int(mode == "auto")
                )


if __name__ == "__main__":
    unittest.main()
