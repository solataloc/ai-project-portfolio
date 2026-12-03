# -*- coding: utf-8 -*-
"""SQLite 存储层。

设计要点：
1. 每条任务必须能回溯到"原话"（source_sentence）——抽取错了要能看见错在哪。
2. 提醒去重靠 reminder_log 表，不靠内存标志位——进程重启后仍不重复打扰。
3. 状态机只有三个态：open / done / dropped。不要造第五第六个态。
"""
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT    NOT NULL,
    owner         TEXT    NOT NULL,
    due_date      TEXT,                      -- ISO 日期，可空（会标为待补）
    status        TEXT    NOT NULL DEFAULT 'open',
    meeting       TEXT    NOT NULL DEFAULT '',   -- 会议标识，如 2026-10-22 周会
    source_sentence TEXT  NOT NULL DEFAULT '',   -- 抽取所依据的原话
    created_at    TEXT    NOT NULL,
    updated_at    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS reminder_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id    INTEGER NOT NULL,
    level      TEXT    NOT NULL,             -- due_soon / overdue
    sent_at    TEXT    NOT NULL,
    UNIQUE(task_id, level)
);

CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(due_date);
"""


def connect(path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: str) -> None:
    with connect(path) as conn:
        conn.executescript(SCHEMA)


@contextmanager
def session(path: str):
    conn = connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def add_task(conn, title, owner, due_date, meeting="", source_sentence="") -> int:
    t = now()
    cur = conn.execute(
        "INSERT INTO tasks (title, owner, due_date, status, meeting, source_sentence,"
        " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
        (title, owner, due_date, "open", meeting, source_sentence, t, t),
    )
    return cur.lastrowid


def list_tasks(conn, status=None, owner=None):
    sql = "SELECT * FROM tasks WHERE 1=1"
    args = []
    if status:
        sql += " AND status = ?"
        args.append(status)
    if owner:
        sql += " AND owner = ?"
        args.append(owner)
    sql += " ORDER BY COALESCE(due_date, '9999-12-31'), id"
    return conn.execute(sql, args).fetchall()


def set_status(conn, task_id, status) -> bool:
    if status not in ("open", "done", "dropped"):
        raise ValueError(f"非法状态: {status}")
    cur = conn.execute("UPDATE tasks SET status=?, updated_at=? WHERE id=?",
                       (status, now(), task_id))
    return cur.rowcount > 0


def due_tasks(conn, as_of: date):
    """返回所有 open 且已到期（due_date <= as_of）的任务。"""
    rows = conn.execute(
        "SELECT * FROM tasks WHERE status='open' AND due_date IS NOT NULL AND due_date <= ?"
        " ORDER BY due_date", (as_of.isoformat(),))
    return rows.fetchall()


def already_reminded(conn, task_id, level) -> bool:
    r = conn.execute("SELECT 1 FROM reminder_log WHERE task_id=? AND level=?",
                     (task_id, level)).fetchone()
    return r is not None


def mark_reminded(conn, task_id, level) -> bool:
    """返回 True 表示本次新写入；False 表示之前已提醒过（唯一约束拦下）。"""
    try:
        conn.execute("INSERT INTO reminder_log (task_id, level, sent_at) VALUES (?,?,?)",
                     (task_id, level, now()))
        return True
    except sqlite3.IntegrityError:
        return False


def stats(conn) -> dict:
    out = {}
    for r in conn.execute("SELECT status, COUNT(*) c FROM tasks GROUP BY status"):
        out[r["status"]] = r["c"]
    out["total"] = conn.execute("SELECT COUNT(*) c FROM tasks").fetchone()["c"]
    out["no_due"] = conn.execute(
        "SELECT COUNT(*) c FROM tasks WHERE due_date IS NULL").fetchone()["c"]
    return out
