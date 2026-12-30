"""Run with python -X utf8 -B tests/first_management.py. Synthetic data only."""

import contextlib
import gc
import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import uuid

g = (
    pathlib.Path(__file__).resolve().parents[1]
    / "plugins/codex-session-manager/skills/codex-session-manager/scripts/guard.py"
)
sys.path.insert(0, str(g.parent))
import guard  # noqa: E402
import organize  # noqa: E402

with tempfile.TemporaryDirectory() as td, contextlib.ExitStack() as stack:
    stack.callback(gc.collect)
    home = pathlib.Path(td).resolve()
    os.environ["CODEX_HOME"] = str(home)
    for mod in (guard, organize):
        mod.home = home
        mod.root = home / "skills" / "testing"
    state = guard.state = home / "codex-session-manager"
    state.mkdir()
    guard.WSL = organize.WSL = "--wsl" in sys.argv
    guard.host_id = "remote-wsl:Demo" if guard.WSL else "local"
    # Exercise both adapters without requiring Desktop or a real user profile.
    from unittest.mock import patch

    if not (
        guard.WSL
        and sys.platform == "linux"
        and "microsoft" in os.uname().release.lower()
    ):
        stack.enter_context(patch.object(guard.sys, "platform", "win32"))
    sessions = home / "sessions"
    sessions.mkdir()
    cfg = dict(
        protected=[],
        pinned=[],
        managed={},
        since=10,
        sections={x: [x, x] for x in ["active", "review", "tools"]},
    )
    cfg.update(hostId=guard.host_id, home=str(home), schema=1, mode="manual")

    def save():
        (state / "policy.json").write_text(json.dumps(cfg))

    save()
    c = sqlite3.connect(home / "state_5.sqlite")
    stack.callback(c.close)
    c.execute(
        "create table threads(id,name,title,created_at_ms,thread_section_id,cwd,archived,is_pinned,originator,thread_source,agent_role,rollout_path)"
    )
    z = sqlite3.connect(home / ".codex-global-state.sqlite")
    z.execute("create table settings(key,value)")
    z.execute(
        "insert into settings values('sidebar-custom-sections-v3',?)",
        (
            json.dumps(
                {
                    "g": {
                        "sections": [
                            dict(id=x, name=x, hostSectionIds={"local": x + "1"})
                            for x in cfg["sections"]
                        ]
                    }
                }
            ),
        ),
    )
    z.commit()
    z.close()
    if guard.WSL:
        c.execute("create table thread_sections(id,name)")
        c.executemany(
            "insert into thread_sections values(?,?)",
            [(x + "1", x) for x in cfg["sections"]],
        )
        c.commit()

    def add(name, section=None, src="user", count=1):
        tid = str(uuid.uuid4())
        os.environ["CODEX_THREAD_ID"] = tid
        f = sessions / (tid + ".jsonl")
        f.write_text(
            json.dumps(
                dict(
                    type="event_msg",
                    timestamp="2026-12-16T12:00:00.000Z",
                    payload=dict(type="task_started"),
                )
            )
        )
        with (home / "session_index.jsonl").open("a") as fp:
            for _ in range(count):
                print(
                    json.dumps(
                        dict(
                            id=tid,
                            thread_name=name,
                            updated_at="2026-12-16T12:00:01.1111111Z",
                        )
                    ),
                    file=fp,
                )
        c.execute(
            "insert into threads(id,name,title,created_at_ms,thread_section_id,cwd,archived,is_pinned,originator,thread_source,agent_role,rollout_path) values(?,?, 'message',20,?,'',0,0,'Codex Desktop',?,null,?)",
            (tid, name, section, src, str(f)),
        )
        c.commit()
        return tid

    def run(*args):
        sys.argv = ["guard.py", *args]
        try:
            return guard.run()
        except ValueError as e:
            return str(e)

    def edit(tid, name, section):
        c.execute(
            "update threads set name=?,thread_section_id=? where id=?",
            (name, section, tid),
        )
        c.commit()

    normalized = "[DEMO] 订单列表 · 分支切换"
    for title, section, source, count, rename, move in [
        ("分支切换", None, "user", 1, True, True),
        ("[DEMO][A] 任务", None, "agent_created_thread", 1, False, True),
        ("个人标题", None, "user", 2, False, True),
        ("自定义", None, "user", 0, False, True),
        ("学习", "tools1", "user", 1, True, False),
        ("个人标题", "active1", "user", 2, False, False),
        ("☆ [DEMO][A] 保留", "review1", "user", 1, False, False),
    ]:
        i = add(title, section, source, count)
        r = run("check")
        assert run() == r
        assert r["actions"] == dict(rename=rename, assign_section=move, record=True), r
        final = normalized if rename else title
        actual = section or "active1"
        edit(i, final, actual)
        assert isinstance(run("record", final, actual[:-1], "bad"), str)
        assert run("record", final, actual[:-1], r["token"])["recorded"]
        if not move:
            assert run()["skip"] == "manual section"
            assert run("record", final, actual[:-1]) == "manual section"
            edit(i, final, None)
            assert run()["skip"] == "manual section"
            edit(i, final, actual)
        else:
            assert not run()["new"] and run()["title_locked"] == (not rename)
    viewer = add("查看")
    results = organize.inspect()
    assert len(results["candidates"]) == 4, results
    for item in results["candidates"]:
        if item["title"] == "个人标题":
            edit(item["id"], item["title"], "review1")
            assert organize.inspect((item["id"], "active", "review", item["token"]))[
                "recorded"
            ]
            os.environ["CODEX_THREAD_ID"] = item["id"]
            assert run()["title_locked"]
    i = add("用户自定", None, "user", 2)
    r = run()
    edit(i, "被修改", "active1")
    assert isinstance(run("record", "被修改", "active", r["token"]), str)
    i = add("用户自定", "review1")
    r = run()
    edit(i, normalized, "active1")
    assert isinstance(run("record", normalized, "active", r["token"]), str)
    i = add("历史")
    cfg["protected"] = [i]
    save()
    assert run("check") == run() == "protected"
    assert run("adopt-plan", "tools") == "protected"
    cfg["protected"] = []
    save()
    plan = run("adopt-plan", "tools")
    edit(i, "历史", "tools1")
    assert run("adopt-confirm", "tools", plan["token"])["adopted"]
    i = add("旧基准", "active1")
    cfg["managed"][i] = ["旧基准", "active"]
    save()
    assert not run()["title_locked"]
    edit(i, "手改", "active1")
    assert run()["title_locked"]
    edit(i, "手改", "review1")
    assert run()["skip"] == "manual section"
    i = add("old")
    c.execute("update threads set created_at_ms=1 where id=?", (i,))
    c.commit()
    assert run("check") == "existing or customized"
    i = add("已置顶")
    c.execute("update threads set is_pinned=1 where id=?", (i,))
    c.commit()
    assert run("check") == "not personal desktop user chat"
    i = add("已归档")
    c.execute("update threads set archived=1 where id=?", (i,))
    c.commit()
    assert run("check") == "not personal desktop user chat"
    i = add("保留", "active1")
    before = organize.inspect()
    assert not any(t["id"] == i and t["section_locked"] for t in before["unmanaged"])
    os.environ["CODEX_THREAD_ID"] = viewer
    assert any(
        t["id"] == i and t["section_locked"] for t in organize.inspect()["unmanaged"]
    )
    for label in [
        "[DEMO] 订单列表",
        "[DEMO][DEMO-12] 订单查询",
        "☆ [WEB] 操作日志",
        "☆ [DEMO][DEMO-2] 订单权限",
    ]:
        star = "☆ " if label.startswith("☆ ") else ""
        i = add(star + "原名")
        plan = run("adopt-plan", "tools", "--rename", label)
        assert plan["renameTo"] == label
        edit(i, label, "tools1")
        assert run("adopt-confirm", "tools", plan["token"])["adopted"]
        assert not run()["new"]
        if not star:
            i = add("初始")
            r = run("check")
            edit(i, label, "active1")
            assert run("record", label, "active", r["token"])["recorded"]
    for bad in [
        "[DEMO] [B] 身份",
        "[DEMO][A] 订单权限",
        "☆ [DEMO][b] 用量管理",
        "[DEMO][Ｂ] 授权",
    ]:
        assert not guard.valid_title(bad)
    i = add("初始")
    r = run("check")
    bad = "[DEMO][A] 订单权限"
    assert run("adopt-plan", "tools", "--rename", bad) == "invalid normalized title"
    edit(i, bad, "active1")
    assert run("record", bad, "active", r["token"]) == "rename not confirmed"
    for bad in [
        "无标签",
        "[] 标题",
        "[DEMO][] 标题",
        "[DEMO][A][B] 标题",
        "[DEMO] ",
        "[DEMO] 两行\n标题",
    ]:
        assert not guard.valid_title(bad)
    assert guard.valid_title("[DEMO][AUDIT] 原有标题")
    # Only the active, top-level paginated Desktop chat can use the NULL fallback.
    i = add("[TOOL] 原标题", src=None)
    for col in (
        "source",
        "history_mode",
        "first_user_message",
        "agent_path",
        "agent_nickname",
        "attached_thread_parent_id",
    ):
        c.execute("alter table threads add column " + col + " text")
    c.execute(
        "update threads set source='vscode',history_mode='paginated',first_user_message='hello' where id=?",
        (i,),
    )
    c.commit()
    assert run("check") == "not personal desktop user chat"
    os.environ["CODEX_SESSION_ID"] = i
    assert run("check")["title_locked"]
    assert run("adopt-plan", "tools", "--rename", "[TOOL] 新标题")["threadId"] == i
    for col, bad in [
        ("is_pinned", 1),
        ("archived", 1),
        ("agent_role", "worker"),
        ("agent_path", "child"),
        ("attached_thread_parent_id", "parent"),
        ("agent_nickname", "bot"),
        ("originator", "cli"),
        ("source", "cli"),
        ("thread_source", "unknown"),
        ("history_mode", "other"),
        ("first_user_message", ""),
    ]:
        old = c.execute("select " + col + " from threads where id=?", (i,)).fetchone()[
            0
        ]
        c.execute("update threads set " + col + "=? where id=?", (bad, i))
        c.commit()
        assert run("check") == "not personal desktop user chat", col
        c.execute("update threads set " + col + "=? where id=?", (old, i))
        c.commit()
    c.execute("update threads set rollout_path='' where id=?", (i,))
    c.commit()
    assert run("check") == "unknown desktop session"
    # Explicit rename is independent of both automatic locks.
    i = add("Export orders", "review1")
    rec = state / (i + ".json")
    flags = {"title_locked": True, "section_locked": False}
    rec.write_text(json.dumps(["Export orders", "review", flags]))
    new = "[DEMO] 订单导出格式"
    assert run("check")["title_locked"]
    plan = run("rename-plan", new)
    confirm = ("rename-confirm", new, plan["title"], plan["token"])
    assert run(*confirm) == "rename changed or not confirmed"
    edit(i, new, "active1")
    assert run(*confirm) == "rename changed or not confirmed"
    edit(i, new, "review1")
    assert run(*confirm)["managed"] and run("check")["title_locked"]
    assert json.loads(rec.read_text(encoding="utf8")) == [new, "review", flags]
    assert run(*confirm) == "rename changed or not confirmed"
    edit(i, "☆ 手动", "active1")
    assert run("rename-plan", new) == "priority changed"
    assert run("rename-plan", "☆ 非规范") == "invalid normalized title"
    r = run("rename-plan", "☆ " + new)
    edit(i, "☆ " + new, "active1")
    assert run("rename-confirm", r["renameTo"], r["title"], r["token"])["managed"]
    assert run("check")["skip"] == "manual section"
    i = add("未纳管", None, "user", 2)
    r = run("rename-plan", new)
    edit(i, new, None)
    assert not run("rename-confirm", new, r["title"], r["token"])["managed"]
    assert (
        run("check")["actions"]["assign_section"]
        and not (state / (i + ".json")).exists()
    )
    c.execute("update threads set is_pinned=1 where id=?", (i,))
    c.commit()
    assert run("rename-plan", new) == "not personal desktop user chat"
    cfg["protected"].append(i)
    save()
    assert run("rename-plan", new) == "protected"
    print("PASS")
