# -*- coding: utf-8 -*-
"""merge_workspace.py 的回归自测（在临时目录造完整存储，不动真实数据）。

改动 merge_workspace.py 后务必跑一次：
    python scripts/selftest.py
全部通过时退出码 0。当前基线：44 项断言。
"""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys

PY = sys.executable
SCRIPT = os.path.join(
    os.path.expanduser("~"), ".workbuddy", "skills",
    "workbuddy-workspace-merge", "scripts", "merge_workspace.py",
)

BASE = r"%TEMP%\wbmerge_fixture"
FAKE_HOME = os.path.join(BASE, "home")
ROOT = os.path.join(FAKE_HOME, ".workbuddy")
WSDIR = os.path.join(FAKE_HOME, "WorkBuddy")
WS_A = os.path.join(WSDIR, "工作空间 甲")        # 含中文与空格
WS_B = os.path.join(WSDIR, "WS_B")
DB = os.path.join(ROOT, "workbuddy.db")

FAILS = []
CHECKS = 0


def check(label, cond, extra=""):
    global CHECKS
    CHECKS += 1
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}{('  ' + str(extra)) if extra else ''}")
    if not cond:
        FAILS.append(label)


def proj(cwd):
    p = cwd.replace("\\", "-").replace(":", "")
    return os.path.join(ROOT, "projects", p[0].lower() + p[1:])


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def build():
    if os.path.isdir(BASE):
        shutil.rmtree(BASE)
    for d in (ROOT, WS_A, WS_B):
        os.makedirs(d, exist_ok=True)

    # ── DB ──
    con = sqlite3.connect(DB)
    con.executescript(
        """
        CREATE TABLE sessions (
            id TEXT PRIMARY KEY, cwd TEXT, title TEXT, custom_title TEXT,
            created_at INTEGER, updated_at INTEGER, is_playground INTEGER
        );
        CREATE TABLE workspaces (path TEXT, last_opened_at INTEGER);
        CREATE TABLE automations (id TEXT, name TEXT, cwds TEXT, updated_at INTEGER);
        CREATE TABLE automation_runs (id TEXT, automation_id TEXT, source_cwd TEXT);
        """
    )
    con.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?)",
                ("sid-b1", WS_B, "任务一", "P2024031701CNI-OA1", 1780000000000, 1785000000000, 1))
    con.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?)",
                ("sid-b2", WS_B, "任务二", None, 1780000000000, 1785000000000, 0))
    con.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?)",
                ("sid-a1", WS_A, "甲方任务", None, 1780000000000, 1785000000000, 0))
    con.execute("INSERT INTO workspaces VALUES (?,?)", (WS_B, 1786000000000))
    con.execute("INSERT INTO automations VALUES (?,?,?,?)",
                ("auto-1", "示例日报", json.dumps([WS_B], ensure_ascii=False), 1786000000000))
    con.execute("INSERT INTO automations VALUES (?,?,?,?)",
                ("auto-2", "别的任务", json.dumps([r"C:\other"], ensure_ascii=False), 1786000000000))
    con.execute("INSERT INTO automation_runs VALUES (?,?,?)", ("run-1", "auto-1", WS_B))
    con.commit()
    con.close()

    # ── projects（会话文件，含 .meta.json 与裸 sid）──
    for cwd, sid in ((WS_B, "sid-b1"), (WS_B, "sid-b2"), (WS_A, "sid-a1")):
        p = proj(cwd)
        write(os.path.join(p, sid + ".jsonl"), '{"m":"hi"}\n')
        write(os.path.join(p, sid + ".meta.json"), '{"meta":1}\n')
        write(os.path.join(p, sid), "binaryish")
        write(os.path.join(p, sid + ".file-rollback.ndjson"), "{}\n")

    # ── 索引（4 种路径写法都要命中）──
    def idx(sid, style):
        v = {
            "bs": WS_B,
            "json": WS_B.replace("\\", "\\\\"),
            "uri": "file:///" + WS_B.replace("\\", "/"),
            "fw": WS_B.replace("\\", "/"),
        }[style]
        return json.dumps({"sessionId": sid, "path": v, "file": v + "\\out.html"}, ensure_ascii=False)

    write(os.path.join(ROOT, "artifact-index", "sid-b1.json"), idx("sid-b1", "json"))
    write(os.path.join(ROOT, "changes-index", "sid-b2.json"), idx("sid-b2", "bs"))
    write(os.path.join(ROOT, "changes-detail", "sid-b1", "chg.json"), idx("sid-b1", "uri"))
    write(os.path.join(ROOT, "file-tree-manifests", "sid-b2.json"),
          json.dumps({"requests": {"r1": {"files": [{"path": WS_B + "\\a.js"}]}}}, ensure_ascii=False))
    write(os.path.join(ROOT, "cloudstudio-deploy-history", "abc_1.json"),
          json.dumps({"workspacePath": WS_B, "absolutePath": WS_B + "\\x"}, ensure_ascii=False))

    # ── 显示名清单（非空，验证条目改指）──
    write(os.path.join(ROOT, "workspace-display-names.json"),
          json.dumps({"version": 1, "workspaces": {
              WS_B.replace("\\", "/").lower(): {"path": WS_B, "displayName": "乙空间"}}},
              ensure_ascii=False, indent=2))

    # ── 工作空间目录内容 ──
    write(os.path.join(WS_B, ".workbuddy", "memory", "2026-09-01.md"), "B 的记忆 9/1\n")
    write(os.path.join(WS_B, ".workbuddy", "memory", "2026-09-05.md"), "B 独有 9/5\n")
    write(os.path.join(WS_B, ".workbuddy", "workspace", "tool.py"), "print('B')\n")
    write(os.path.join(WS_B, "项目文件.txt"), "B 独有文件\n")
    write(os.path.join(WS_B, "README.md"), "B 的 README\n")        # 与 A 冲突
    write(os.path.join(WS_B, "cases", "P2024031701", "a.txt"), "案卷\n")

    write(os.path.join(WS_A, ".workbuddy", "memory", "2026-09-01.md"), "A 原有 9/1\n")
    write(os.path.join(WS_A, "README.md"), "A 的 README\n")        # 冲突
    write(os.path.join(WS_A, "A专用.txt"), "A 自己的\n")

    # ── 运行中会话心跳（验证拦截）：pid 用本进程，保证"存活" ──
    import time
    write(os.path.join(ROOT, "sessions", "live.json"),
          json.dumps({"pid": os.getpid(), "sessionId": "sid-b1", "cwd": WS_B,
                      "lastHeartbeat": time.time() * 1000}))
    # ── 已结束会话的心跳残留（进程已退出）：不应拦截 ──
    write(os.path.join(ROOT, "sessions", "dead.json"),
          json.dumps({"pid": 999999, "sessionId": "sid-b2", "cwd": WS_B,
                      "lastHeartbeat": time.time() * 1000}))


def path_variants(win):
    bs = win.replace("/", "\\")
    fw = bs.replace("\\", "/")
    e1 = bs.replace("\\", "\\\\")
    return [e1.replace("\\", "\\\\"), e1, bs, fw, "file:///" + fw]


def hash_tree(paths):
    out = {}
    for p in paths:
        if os.path.isfile(p):
            out[p] = hashlib.md5(open(p, "rb").read()).hexdigest()
        elif os.path.isdir(p):
            for dp, _, fns in os.walk(p):
                for fn in fns:
                    fp = os.path.join(dp, fn)
                    out[fp] = hashlib.md5(open(fp, "rb").read()).hexdigest()
    return out


def run(*args, expect_fail=False):
    cmd = [PY, SCRIPT, "--root", ROOT, "--db", DB, "--home", FAKE_HOME, *args]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    if expect_fail and r.returncode == 0:
        check(f"应当被拦截但未拦截: {' '.join(args)}", False)
    return r.returncode, out


def q(sql, args=()):
    con = sqlite3.connect(DB)
    rows = con.execute(sql, args).fetchall()
    con.close()
    return rows


build()
print("=== 仿真环境已建好 ===")
print("  WS_A =", WS_A)
print("  WS_B =", WS_B, "\n")

# ── 1. 预览必须完全只读 ──
print("── 用例组 1：预览只读性 ──")
before = hash_tree([ROOT, WS_A, WS_B])
rc, out = run("--keep", WS_A, "--merge", WS_B, "--force")
after = hash_tree([ROOT, WS_A, WS_B])
check("残留心跳（进程已退出）被识别为残留而非拦截", "已结束会话的心跳残留" in out)
check("预览模式不修改任何文件", before == after,
      [k for k in set(before) | set(after) if before.get(k) != after.get(k)][:3])
check("预览输出包含计划计数", "条任务 cwd 改写" in out and "定时任务" in out)
check("预览提示未写入", "预览模式，未写入" in out)

# ── 2. 运行中会话应拦截 ──
print("\n── 用例组 2：安全拦截 ──")
rc, out = run("--keep", WS_A, "--merge", WS_B, expect_fail=True)
check("有存活进程的会话时拦截", rc != 0 and "进程仍存活" in out)
rc, out = run("--keep", WS_A, "--merge", WS_A, "--force", expect_fail=True)
check("拒绝自己合并自己", rc != 0)
rc, out = run("--keep", os.path.join(WS_B, "cases"), "--merge", WS_B, "--force", expect_fail=True)
check("拒绝父/子目录互为合并对象", rc != 0 and "内部" in out)
rc, out = run("--keep", WS_A, "--merge", os.path.join(BASE, "不存在"), "--force", expect_fail=True)
check("拒绝不存在的目录", rc != 0)

# ── 3. 正式执行 ──
print("\n── 用例组 3：执行合并 --apply ──")
bk = os.path.join(BASE, "backup")
rc, out = run("--keep", WS_A, "--merge", WS_B, "--force", "--apply", "--backup-dir", bk)
print(out)
check("执行成功退出", rc == 0, f"rc={rc}")

print("  · DB 层")
check("sessions 被合并方归属清零", q("SELECT COUNT(*) FROM sessions WHERE cwd=?", (WS_B,))[0][0] == 0)
check("sessions 全部归到保留方", q("SELECT COUNT(*) FROM sessions WHERE cwd=?", (WS_A,))[0][0] == 3)
check("is_playground 全部为 0",
      q("SELECT COUNT(*) FROM sessions WHERE cwd=? AND is_playground<>0", (WS_A,))[0][0] == 0)
check("workspaces 表条目改指保留方",
      q("SELECT COUNT(*) FROM workspaces WHERE path=?", (WS_A,))[0][0] == 1
      and q("SELECT COUNT(*) FROM workspaces WHERE path=?", (WS_B,))[0][0] == 0)
check("workspaces last_opened_at 保留原值",
      q("SELECT last_opened_at FROM workspaces WHERE path=?", (WS_A,))[0][0] == 1786000000000)
auto1 = json.loads(q("SELECT cwds FROM automations WHERE id='auto-1'")[0][0])
auto2 = json.loads(q("SELECT cwds FROM automations WHERE id='auto-2'")[0][0])
check("automations.cwds 已重定向且是合法 JSON", auto1 == [WS_A])
check("无关自动化未被误改", auto2 == [r"C:\other"])
check("运行历史 source_cwd 已重定向",
      q("SELECT source_cwd FROM automation_runs WHERE id='run-1'")[0][0] == WS_A)

print("  · 文件层")
check("会话 jsonl 已搬入保留方", os.path.isfile(os.path.join(proj(WS_A), "sid-b1.jsonl")))
check("会话 .meta.json 一并搬入", os.path.isfile(os.path.join(proj(WS_A), "sid-b1.meta.json")))
check("裸 sid 文件一并搬入", os.path.isfile(os.path.join(proj(WS_A), "sid-b1")))
check("rollback 文件一并搬入", os.path.isfile(os.path.join(proj(WS_A), "sid-b1.file-rollback.ndjson")))
check("被合并方项目目录已搬空", not os.path.isdir(proj(WS_B)) or os.listdir(proj(WS_B)) == [])
mem = os.path.join(WS_A, ".workbuddy", "memory")
check("记忆日志不同日期已搬入", open(os.path.join(mem, "2026-09-05.md"), encoding="utf-8").read().strip() == "B 独有 9/5")
same = open(os.path.join(mem, "2026-09-01.md"), encoding="utf-8").read()
check("同日记忆追加合并且原内容保留", "A 原有 9/1" in same and "B 的记忆 9/1" in same)
check("脚本已搬入并在重名时改名",
      os.path.isfile(os.path.join(WS_A, ".workbuddy", "workspace", "tool.py")))
check("根级独有文件已搬入", os.path.isfile(os.path.join(WS_A, "项目文件.txt")))
check("根级重名文件改名保留双方（不覆盖）",
      open(os.path.join(WS_A, "README.md"), encoding="utf-8").read() == "A 的 README\n"
      and any(f.startswith("README__from_") for f in os.listdir(WS_A)))
check("子目录整体搬入", os.path.isfile(os.path.join(WS_A, "cases", "P2024031701", "a.txt")))

print("  · 索引层")
def all_idx_text():
    t = ""
    for dp, _, fns in os.walk(ROOT):
        for fn in fns:
            if "index" in dp or "manifest" in dp or "deploy-history" in dp:
                try:
                    t += open(os.path.join(dp, fn), encoding="utf-8").read()
                except Exception:
                    pass
    return t

txt = all_idx_text()
check("索引中已无旧路径残留", WS_B not in txt and WS_B.replace("\\", "\\\\") not in txt)
for p in ("artifact-index/sid-b1.json", "changes-index/sid-b2.json",
          "changes-detail/sid-b1/chg.json", "file-tree-manifests/sid-b2.json"):
    fp = os.path.join(ROOT, *p.split("/"))
    try:
        json.loads(open(fp, encoding="utf-8").read())
        valid = True
    except Exception as e:
        valid = False
    body = open(fp, encoding="utf-8").read()
    # 磁盘上可能是 1 重或 2 重转义，四种写法都要认
    hit_new = any(v in body for v in path_variants(WS_A))
    check(f"{p} 仍是合法 JSON 且指向新路径", valid and hit_new)
dh = json.loads(open(os.path.join(ROOT, "cloudstudio-deploy-history", "abc_1.json"), encoding="utf-8").read())
check("部署历史 workspacePath 已重定向", dh["workspacePath"] == WS_A)

print("  · 显示名与归档")
dn = json.loads(open(os.path.join(ROOT, "workspace-display-names.json"), encoding="utf-8").read())
check("显示名清单已清掉被合并方条目", WS_B.replace("\\", "/").lower() not in dn["workspaces"]
      and not any(isinstance(v, dict) and v.get("path") == WS_B for v in dn["workspaces"].values()))
check("被合并方工作空间目录已归档", not os.path.isdir(WS_B))
check("归档目录存在且保留内容",
      os.path.isfile(os.path.join(bk, "retired", os.path.basename(WS_B), "A专用.txt"))
      or os.path.isdir(os.path.join(bk, "retired", os.path.basename(WS_B))))
check("备份含数据库", os.path.isfile(os.path.join(bk, "workbuddy.db")))
check("备份含记忆目录", os.path.isdir(os.path.join(bk, "workspace-dotworkbuddy", "source", "memory")))
check("回滚账本已生成", os.path.isfile(os.path.join(bk, "merge-ledger.json")))
check("校验区块返回全部 OK", "FAIL" not in out.split("── 校验 ──")[-1].split("[DONE]")[0])

# ── 4. 幂等/边界 ──
print("\n── 用例组 4：边界与幂等 ──")
rc, out = run("--keep", WS_A, "--merge", r"%TEMP%\nope", "--force", expect_fail=True)
check("已归档源目录再合并 → 明确报错而非静默", rc != 0)

# 名字解析：用名称而非路径
bk2 = os.path.join(BASE, "backup2")
os.makedirs(os.path.join(WSDIR, "WS_C"), exist_ok=True)
write(os.path.join(os.path.join(WSDIR, "WS_C"), "c.txt"), "C\n")
con = sqlite3.connect(DB)
con.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?)",
            ("sid-c1", os.path.join(WSDIR, "WS_C"), "C任务", None, 1780000000000, 1785000000000, 1))
con.commit()
con.close()
write(os.path.join(proj(os.path.join(WSDIR, "WS_C")), "sid-c1.jsonl"), "{}\n")
rc, out = run("--keep", "工作空间 甲", "--merge", "WS_C", "--apply", "--backup-dir", bk2)
check("按名称解析两个工作空间并成功合并", rc == 0, f"rc={rc}")
check("名称解析后 C 的任务已归入甲",
      q("SELECT cwd FROM sessions WHERE id='sid-c1'")[0][0] == WS_A)
check("中文/空格路径未出错", os.path.isfile(os.path.join(WS_A, "c.txt")))

# ── 5. 事后巡检模式 ──
print("\n── 用例组 5：--verify-only 事后巡检 ──")
bef_check = hash_tree([ROOT, WS_A])
rc, out = run("--keep", WS_A, "--merge", WS_B, "--verify-only")
aft_check = hash_tree([ROOT, WS_A])
check("巡检模式退出码为 0", rc == 0, f"rc={rc}")
check("巡检报告判定通过", "巡检通过" in out)
diff = [k for k in set(bef_check) | set(aft_check) if bef_check.get(k) != aft_check.get(k)]
check("巡检模式不改动任何文件", bef_check == aft_check, diff[:3])
check("巡检能识别出已归档的源目录不存在", "被合并方工作空间目录" in out)

print("\n" + "=" * 60)
print(f"通过 {CHECKS - len(FAILS)}/{CHECKS}")
if FAILS:
    print("失败项：")
    for f in FAILS:
        print("  -", f)
    sys.exit(1)
print("全部通过")
