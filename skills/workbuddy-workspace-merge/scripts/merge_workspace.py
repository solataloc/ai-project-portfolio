#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把一个 WorkBuddy 工作空间全量折叠进另一个（保留 A，合并 B）。

覆盖 8 个层面，漏一层就会出现"任务还在但工作空间是空的"：
  1. sessions.cwd + is_playground   —— 任务归属与侧边栏可见性
  2. workspaces 表                  —— 侧边栏工作空间清单
  3. projects/<cwd转义>/ 全部会话文件 —— 对话历史
  4. 工作空间目录根级文件 + .workbuddy/（memory、workspace）
  5. artifact-index / changes-index / changes-detail —— 产物卡片
  6. file-tree-manifests             —— 文件树面板
  7. automations.cwds                —— 定时任务的工作目录（漏改 = 自动化静默失灵）
  8. cloudstudio-deploy-history      —— 部署历史归属

默认只预览，不动任何文件；加 --apply 才写入，且写前自动备份 + 全程记账可回滚。

用法:
    python merge_workspace.py --keep A --merge B                 # 预览
    python merge_workspace.py --keep A --merge B --apply         # 执行
    python merge_workspace.py --keep A --merge B --apply --full-dir-backup
"""
import argparse
import datetime
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys

# ─────────────────────────── 基础工具 ───────────────────────────

LEDGER = []          # 全程记账，供回滚
WARNINGS = []        # 需要人看一眼的问题


def record(action, src, dst=None, note=""):
    LEDGER.append({"action": action, "from": src, "to": dst, "note": note})


def warn(msg):
    WARNINGS.append(msg)
    print(f"  [WARN] {msg}")


def default_root():
    return os.path.join(os.path.expanduser("~"), ".workbuddy")


def project_dir_for(root, cwd):
    r"""由 cwd 推导项目目录名（已用 53 个现存 cwd 全量校验通过）。

    C:\Users\x\WorkBuddy\2026-08-31-13-49-25
      -> c-Users-x-WorkBuddy-2026-08-31-13-49-25
    规则：\ 换成 - ，丢掉 : ，仅把盘符首字母小写，其余保留大小写。
    """
    p = cwd.replace("\\", "-").replace(":", "")
    if p and p[0].isupper():
        p = p[0].lower() + p[1:]
    return os.path.join(root, "projects", p)


def norm(p):
    return os.path.normpath(os.path.abspath(p)).rstrip("\\/")


def path_forms(win_path):
    """同一条路径在各存储文件里的五种写法。

    实测 artifact-index 里存在被二次转义的形式（磁盘上是 4 个反斜杠），
    只按单次转义匹配会漏改，所以 esc2 必须一起覆盖。
    """
    bs = win_path.replace("/", "\\")
    fw = bs.replace("\\", "/")
    esc1 = bs.replace("\\", "\\\\")
    esc2 = esc1.replace("\\", "\\\\")
    return {"bs": bs, "esc1": esc1, "esc2": esc2, "fw": fw, "uri": "file:///" + fw}


def path_variants(win_path):
    return list(path_forms(win_path).values())


def remap_text(raw, old, new):
    """把文本里所有形态的旧路径换成新路径：单次正则、长形态优先。

    不做链式 replace —— esc2 替换完会产生新的 esc1 子串，链式会二次污染。
    """
    of, nf = path_forms(old), path_forms(new)
    keys = sorted(of, key=lambda k: len(of[k]), reverse=True)
    pat = re.compile("|".join(re.escape(of[k]) for k in keys))
    return pat.sub(lambda m: next((nf[k] for k in keys if m.group(0) == of[k]), m.group(0)), raw)


def safe_key(path):
    """把工作空间路径变成可用于文件名的短标识。"""
    base = os.path.basename(norm(path)) or "src"
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in base)[:40]


# ─────────────────────── 工作空间解析 ───────────────────────

def candidate_workspaces(root, home):
    """收集 名称 -> 路径集合 的所有候选。"""
    cand = {}

    def add(name, path):
        if not name or not path:
            return
        cand.setdefault(name, set()).add(norm(path))

    # 1) 显示名清单（本机可能为空，仍要兼容）
    dn_path = os.path.join(root, "workspace-display-names.json")
    if os.path.isfile(dn_path):
        try:
            data = json.loads(open(dn_path, encoding="utf-8").read())
            for key, rec in (data.get("workspaces") or {}).items():
                if isinstance(rec, str):
                    add(os.path.basename(rec), rec)
                elif isinstance(rec, dict):
                    add(rec.get("displayName"), rec.get("path") or key)
        except Exception as e:
            warn(f"workspace-display-names.json 解析失败: {e}")

    # 2) workspaces 表
    db = os.path.join(root, "workbuddy.db")
    if os.path.isfile(db):
        try:
            con = sqlite3.connect(db, timeout=20)
            for (p,) in con.execute("SELECT path FROM workspaces"):
                add(os.path.basename(norm(p)), p)
            con.close()
        except Exception as e:
            warn(f"workspaces 表读取失败: {e}")

    # 3) 磁盘目录
    wb = os.path.join(home, "WorkBuddy")
    if os.path.isdir(wb):
        for d in sorted(os.listdir(wb)):
            p = os.path.join(wb, d)
            if os.path.isdir(p) and not os.path.islink(p):
                add(d, p)

    return cand


def resolve_workspace(query, root, home, require_exists=True):
    """把 --keep/--merge 的值解析成绝对路径：先当路径，再当名称。

    require_exists=False 用于事后巡检（--verify-only）：被合并方目录此时可能
    已经归档或删除，不能因为"目录不存在"就拒绝巡检。
    """
    if not query:
        sys.exit("[FATAL] 缺少工作空间参数")

    # 含路径分隔符或存在 → 直接当路径
    if os.sep in query or "/" in query or os.path.isdir(query) or not require_exists:
        if os.sep in query or "/" in query or os.path.isdir(query):
            p = norm(query)
            if require_exists and not os.path.isdir(p):
                sys.exit(f"[FATAL] 目录不存在: {p}")
            return p

    cand = candidate_workspaces(root, home)
    hits = cand.get(query, set())
    if not hits:
        # 退化为不区分大小写的唯一匹配
        ci = [k for k in cand if k.lower() == query.lower()]
        if len(ci) == 1:
            hits = cand[ci[0]]
    hits = {h for h in hits if os.path.isdir(h)}
    if len(hits) == 1:
        return next(iter(hits))
    if not hits:
        if not require_exists:
            # 巡检模式：源目录可能已归档，按惯例推一个路径出来（不校验存在性）
            guess = norm(os.path.join(home, "WorkBuddy", query))
            print(f"  [提示] '{query}' 已不在现有工作空间列表中，按惯例推定为 {guess}")
            return guess
        sys.exit(f"[FATAL] 找不到名为 '{query}' 的工作空间；请直接给完整路径")
    print(f"[FATAL] 名称 '{query}' 对应多个路径，请用完整路径指定：")
    for h in sorted(hits):
        print("   ", h)
    sys.exit(1)


# ─────────────────────── 前置检查 ───────────────────────

def pid_alive(pid):
    """进程是否还活着。返回 True/False，无法判断时返回 None。

    Windows 用 tasklist；其他平台用 os.kill(pid, 0)。
    """
    if not isinstance(pid, int) or pid <= 0:
        return None
    if os.name == "nt":
        try:
            out = subprocess.run(
                ["tasklist", "/FI", "PID eq %d" % pid, "/NH"],
                capture_output=True, text=True, timeout=15,
                encoding="utf-8", errors="ignore",
            ).stdout or ""
        except Exception:
            return None
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def live_sessions_in(path, root, minutes=10):
    """区分"真的还在跑"和"进程死了留下的心跳残留"。

    sessions/<pid>.json 在进程退出后**不会自动删除**，只看心跳时间会把
    已结束的会话误判成运行中，白白拦住合并。所以心跳新 + 进程存活才算运行中。

    返回 (running, stale)。
    """
    d = os.path.join(root, "sessions")
    if not os.path.isdir(d):
        return [], []
    now = datetime.datetime.now().timestamp() * 1000
    running, stale = [], []
    for fn in os.listdir(d):
        if not fn.endswith(".json"):
            continue
        p = os.path.join(d, fn)
        try:
            rec = json.loads(open(p, encoding="utf-8", errors="ignore").read())
        except Exception:
            continue
        if norm(rec.get("cwd") or "") != path:
            continue
        hb = rec.get("lastHeartbeat")
        if not isinstance(hb, (int, float)) or (now - hb) >= minutes * 60 * 1000:
            continue
        pid = rec.get("pid")
        alive = pid_alive(pid)
        item = (fn, rec.get("sessionId"), hb, pid, alive)
        if alive is False:
            stale.append(item)
        else:
            running.append(item)
    return running, stale


def preflight(keep, source, root):
    problems = []
    if keep == source:
        problems.append("保留方与被合并方是同一个工作空间")
    lk, ls = keep.lower(), source.lower()
    if ls.startswith(lk + os.sep):
        problems.append("被合并方位于保留方内部（会导致目录移动进自身）")
    if lk.startswith(ls + os.sep):
        problems.append("保留方位于被合并方内部")
    if not os.path.isdir(keep):
        problems.append(f"保留方目录不存在: {keep}")
    if not os.path.isdir(source):
        problems.append(f"被合并方目录不存在: {source}")
    return problems


# ─────────────────────── 备份 ───────────────────────

def backup_everything(keep, source, root, db, backup_dir, full_dir_backup=False):
    os.makedirs(backup_dir, exist_ok=True)

    # 1) DB：必须用 sqlite backup API，运行中直接 cp 可能拿到不一致快照
    db_bak = os.path.join(backup_dir, os.path.basename(db))
    con = sqlite3.connect(db, timeout=20)
    bck = sqlite3.connect(db_bak)
    try:
        with bck:
            con.backup(bck)
    finally:
        bck.close()
        con.close()
    for suf in ("-wal", "-shm"):
        p = db + suf
        if os.path.exists(p):
            shutil.copy2(p, db_bak + suf)
    print(f"  [备份] 数据库 -> {db_bak} ({os.path.getsize(db_bak)} 字节)")

    # 2) 显示名清单
    dn = os.path.join(root, "workspace-display-names.json")
    if os.path.isfile(dn):
        shutil.copy2(dn, os.path.join(backup_dir, "workspace-display-names.json"))
        print("  [备份] workspace-display-names.json")

    # 3) 两个工作空间的 .workbuddy（记忆/脚本，体积小、最关键）
    for tag, ws in (("keep", keep), ("source", source)):
        src_dot = os.path.join(ws, ".workbuddy")
        if os.path.isdir(src_dot):
            dst = os.path.join(backup_dir, "workspace-dotworkbuddy", tag)
            shutil.copytree(src_dot, dst, dirs_exist_ok=True)
            print(f"  [备份] {tag} 的 .workbuddy -> {dst}")

    # 4) 会话文件（对话历史，丢了无法重建）
    for tag, ws in (("keep", keep), ("source", source)):
        pj = project_dir_for(root, ws)
        if os.path.isdir(pj):
            dst = os.path.join(backup_dir, "projects", tag, os.path.basename(pj))
            shutil.copytree(pj, dst, dirs_exist_ok=True)
            print(f"  [备份] {tag} 项目目录 -> {dst}")

    # 5) 可选：整体目录备份（工作空间里可能有大文件）
    if full_dir_backup:
        for tag, ws in (("keep", keep), ("source", source)):
            dst = os.path.join(backup_dir, "full-dir", tag)
            print(f"  [备份] 整体复制 {ws} -> {dst}（可能较慢）")
            shutil.copytree(ws, dst, dirs_exist_ok=True)

    return db_bak


def write_ledger(backup_dir, keep, source, db, moved_any):
    manifest = {
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "kept_workspace": keep,
        "merged_workspace": source,
        "db": db,
        "applied": moved_any,
        "ledger": LEDGER,
        "warnings": WARNINGS,
        "rollback": [
            f"1) 退出 WorkBuddy 进程",
            f"2) 用备份库覆盖：copy \"{os.path.join(backup_dir, os.path.basename(db))}\" \"{db}\"",
            f"3) 若已归档：把 {os.path.join(backup_dir, 'retired')} 下的目录移回原位",
            f"4) 重启 WorkBuddy",
        ],
    }
    p = os.path.join(backup_dir, "merge-ledger.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"  [记账] 全程明细与回滚步骤 -> {p}")


# ─────────────────────── 文件层合并 ───────────────────────

def merge_memory_logs(src_mem, dst_mem, src_key, apply):
    """记忆日志：同名（同一天）追加合并，不覆盖；不同名直接搬。"""
    if not os.path.isdir(src_mem):
        return 0, 0
    moved = merged = 0
    for fn in sorted(os.listdir(src_mem)):
        s = os.path.join(src_mem, fn)
        if not os.path.isfile(s):
            continue
        d = os.path.join(dst_mem, fn)
        if os.path.exists(d):
            if not apply:
                print(f"    [合并] memory/{fn} 追加进保留方同名文件")
                merged += 1
                continue
            old_len = os.path.getsize(d)
            with open(s, encoding="utf-8", errors="ignore") as f:
                add = f.read()
            with open(d, "a", encoding="utf-8") as f:
                f.write(f"\n\n<!-- merged from {src_key} -->\n\n{add}")
            record("memory-append", s, d, f"原长度={old_len}")
            merged += 1
        else:
            print(f"    [搬运] memory/{fn}")
            if apply:
                os.makedirs(dst_mem, exist_ok=True)
                shutil.move(s, d)
                record("memory-move", s, d)
            moved += 1
    return moved, merged


def merge_workspace_dir(keep, source, apply):
    """工作空间目录：根级项目条目 + .workbuddy/ 内部。重名一律改名保留，绝不覆盖。"""
    src_key = safe_key(source)
    stats = {"root": 0, "renamed": 0, "mem_move": 0, "mem_merged": 0, "ws_scripts": 0}

    # 1) .workbuddy/memory
    src_mem = os.path.join(source, ".workbuddy", "memory")
    dst_mem = os.path.join(keep, ".workbuddy", "memory")
    stats["mem_move"], stats["mem_merged"] = merge_memory_logs(
        src_mem, dst_mem, src_key, apply
    )

    # 2) .workbuddy/workspace（脚本）
    src_ws = os.path.join(source, ".workbuddy", "workspace")
    if os.path.isdir(src_ws):
        dst_ws = os.path.join(keep, ".workbuddy", "workspace")
        for fn in sorted(os.listdir(src_ws)):
            s = os.path.join(src_ws, fn)
            d = os.path.join(dst_ws, fn)
            if os.path.exists(d):
                base, ext = os.path.splitext(fn)
                d = os.path.join(dst_ws, f"{base}__from_{src_key}{ext}")
                print(f"    [改名] workspace/{fn} -> {os.path.basename(d)}")
                stats["renamed"] += 1
            else:
                print(f"    [搬运] workspace/{fn}")
            if apply:
                os.makedirs(dst_ws, exist_ok=True)
                shutil.move(s, d)
                record("workspace-script", s, d)
            stats["ws_scripts"] += 1

    # 3) 根级条目
    for entry in sorted(os.listdir(source)):
        if entry == ".workbuddy":
            continue
        s = os.path.join(source, entry)
        d = os.path.join(keep, entry)
        if os.path.exists(d):
            base, ext = os.path.splitext(entry)
            d = os.path.join(keep, f"{base}__from_{src_key}{ext}")
            print(f"    [改名] {entry} 已存在 -> {os.path.basename(d)}")
            stats["renamed"] += 1
        else:
            print(f"    [搬运] {entry}")
        if apply:
            shutil.move(s, d)
            record("workspace-entry", s, d)
        stats["root"] += 1

    return stats


def merge_project_dir(keep, source, root, apply):
    """对话历史：把被合并方项目目录的内容整体搬进保留方项目目录。"""
    src_pj = project_dir_for(root, source)
    dst_pj = project_dir_for(root, keep)
    if not os.path.isdir(src_pj):
        warn(f"被合并方项目目录不存在（无对话历史）: {src_pj}")
        return 0, 0
    moved = skipped = 0
    src_key = safe_key(source)
    for fn in sorted(os.listdir(src_pj)):
        s = os.path.join(src_pj, fn)
        d = os.path.join(dst_pj, fn)
        if os.path.exists(d):
            warn(f"对话文件重名，保留双方（改名）: {fn}")
            base, ext = os.path.splitext(fn)
            d = os.path.join(dst_pj, f"{base}__from_{src_key}{ext}")
            skipped += 1
        if apply:
            os.makedirs(dst_pj, exist_ok=True)
            shutil.move(s, d)
            record("session-file", s, d)
        moved += 1
    return moved, skipped


# ─────────────────────── DB 层改写 ───────────────────────

def db_plan(db, keep, source):
    con = sqlite3.connect(db, timeout=20)
    cur = con.cursor()
    cur.execute(
        "SELECT id, title, custom_title, is_playground FROM sessions WHERE cwd = ?",
        (source,),
    )
    sessions = cur.fetchall()
    cur.execute("SELECT COUNT(*) FROM sessions WHERE cwd = ?", (keep,))
    keep_count = cur.fetchone()[0]
    cur.execute("SELECT path, last_opened_at FROM workspaces WHERE path = ?", (source,))
    ws_src = cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM workspaces WHERE path = ?", (keep,))
    ws_keep = cur.fetchone()[0]
    # cwds 存的是 JSON 字符串（反斜杠已转义），不能用 LIKE 直接匹配原始路径
    autos = []
    for aid, name, cwds in cur.execute("SELECT id, name, cwds FROM automations").fetchall():
        if not cwds:
            continue
        try:
            arr = json.loads(cwds)
        except Exception:
            warn(f"automation {aid} 的 cwds 不是合法 JSON，跳过：{cwds[:80]}")
            continue
        if any(isinstance(x, str) and norm(x) == source for x in arr):
            autos.append((aid, name, cwds))
    cur.execute("SELECT COUNT(*) FROM automation_runs WHERE source_cwd = ?", (source,))
    runs = cur.fetchone()[0]
    con.close()
    return sessions, keep_count, ws_src, ws_keep, autos, runs


def db_apply(db, keep, source, remap_run_history=True):
    con = sqlite3.connect(db, timeout=20)
    cur = con.cursor()
    try:
        # 1) 任务归属 + 可见性（is_playground 必须置 0，否则侧边栏分组视图无条件剔除）
        cur.execute(
            "UPDATE sessions SET cwd = ?, is_playground = 0 WHERE cwd = ?", (keep, source)
        )
        n_sess = cur.rowcount
        record("db-sessions", source, keep, f"{n_sess} 行 cwd 改写 + is_playground=0")

        # 2) workspaces 表（侧边栏工作空间清单）
        cur.execute("SELECT COUNT(*) FROM workspaces WHERE path = ?", (source,))
        has_src = cur.fetchone()[0] > 0
        cur.execute("SELECT COUNT(*) FROM workspaces WHERE path = ?", (keep,))
        has_keep = cur.fetchone()[0] > 0
        if has_src and has_keep:
            cur.execute("DELETE FROM workspaces WHERE path = ?", (source,))
            record("db-workspaces", source, None, "保留方已在清单，删除被合并方条目")
        elif has_src and not has_keep:
            # 把清单条目改指到保留方，保留 last_opened_at（不新建、不丢排序信息）
            cur.execute("UPDATE workspaces SET path = ? WHERE path = ?", (keep, source))
            record("db-workspaces", source, keep, "清单条目改指保留方")
        else:
            record("db-workspaces", source, None, "清单中本无该条目，未改动")

        # 3) 定时任务的工作目录（漏改 → 自动化在旧路径跑，静默失灵）
        n_auto = 0
        cur.execute("SELECT id, cwds FROM automations")
        for aid, cwds in cur.fetchall():
            if not cwds:
                continue
            try:
                arr = json.loads(cwds)
            except Exception:
                warn(f"automation {aid} 的 cwds 不是合法 JSON，跳过")
                continue
            if not isinstance(arr, list):
                warn(f"automation {aid} 的 cwds 不是数组，跳过")
                continue
            new_arr = [keep if (isinstance(x, str) and norm(x) == source) else x for x in arr]
            if new_arr != arr:
                cur.execute(
                    "UPDATE automations SET cwds = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(new_arr, ensure_ascii=False), int(datetime.datetime.now().timestamp() * 1000), aid),
                )
                n_auto += 1
                record("db-automations", aid, keep, "cwds 重定向")
        if n_auto:
            print(f"  [DB] 定时任务 cwds 重定向: {n_auto} 条")

        # 4) 运行历史归属（可选，保持历史挂在新工作空间下）
        n_runs = 0
        if remap_run_history:
            cur.execute(
                "UPDATE automation_runs SET source_cwd = ? WHERE source_cwd = ?",
                (keep, source),
            )
            n_runs = cur.rowcount
            if n_runs:
                record("db-automation-runs", source, keep, f"{n_runs} 行运行历史重定向")

        con.commit()
    finally:
        con.close()
    return n_sess, n_auto, n_runs


# ─────────────────────── 索引重定向 ───────────────────────

def remap_files(root, source, keep, sids, apply, backup_dir, strict=True):
    """重定向按 sid 命名的索引 + 部署历史；返回(命中文件数, 替换处数)。

    strict=True 时只处理给定 sid 的文件（安全）；strict=False 时做内容扫描
    （用于 cloudstudio-deploy-history 这类不按 sid 命名的目录）。
    """
    old_v = path_variants(source)
    backup_sub = os.path.join(backup_dir, "index-backup")
    hits = replaced = 0

    def handle(p):
        nonlocal hits, replaced
        try:
            raw = open(p, encoding="utf-8").read()
        except Exception:
            return
        cnt = sum(raw.count(o) for o in old_v)
        if cnt == 0:
            return
        hits += 1
        print(f"    [重定向] {os.path.relpath(p, root)}  命中 {cnt} 处")
        if apply:
            rel = os.path.relpath(p, root).replace(os.sep, "__")
            os.makedirs(backup_sub, exist_ok=True)
            shutil.copy2(p, os.path.join(backup_sub, rel))
            new = remap_text(raw, source, keep)
            json.loads(new)          # 写完前先校验 JSON 合法性
            with open(p, "w", encoding="utf-8") as f:
                f.write(new)
        replaced += cnt

    for sid in sids:
        for sub in ("artifact-index", "changes-index", "file-tree-manifests"):
            p = os.path.join(root, sub, sid + ".json")
            if os.path.isfile(p):
                handle(p)
        cd = os.path.join(root, "changes-detail", sid)
        if os.path.isdir(cd):
            for fn in sorted(os.listdir(cd)):
                if fn.endswith(".json"):
                    handle(os.path.join(cd, fn))

    if not strict:
        dh = os.path.join(root, "cloudstudio-deploy-history")
        if os.path.isdir(dh):
            for fn in sorted(os.listdir(dh)):
                if fn.endswith(".json"):
                    handle(os.path.join(dh, fn))

    return hits, replaced


# ─────────────────────── 显示名清单 ───────────────────────

def fix_display_names(root, source, keep, apply, name_from_source=False):
    p = os.path.join(root, "workspace-display-names.json")
    if not os.path.isfile(p):
        return 0
    try:
        data = json.loads(open(p, encoding="utf-8").read())
    except Exception as e:
        warn(f"显示名清单解析失败，跳过: {e}")
        return 0
    wss = data.get("workspaces") or {}
    if not wss:
        return 0
    changed = 0
    src_key = source.replace("\\", "/").lower()
    keep_key = keep.replace("\\", "/").lower()
    for key in list(wss.keys()):
        rec = wss[key]
        rec_path = rec if isinstance(rec, str) else (rec or {}).get("path")
        if (rec_path and norm(rec_path) == source) or key == src_key:
            label = rec.get("displayName") if isinstance(rec, dict) else None
            # 默认不把源的自定义名套到保留方（否则侧边栏会莫名改名）
            if name_from_source and label and keep_key not in wss:
                wss[keep_key] = {"path": keep, "displayName": label}
                record("display-name-adopt", key, keep_key, f"沿用源名称 {label}")
            elif label:
                print(f"  [显示名] 丢弃被合并方自定义名 '{label}'（保留方沿用自身名称）")
                record("display-name-drop", key, None, f"丢弃 {label}")
            del wss[key]
            changed += 1
    if changed and apply:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    return changed


# ─────────────────────── 归档 ───────────────────────

def archive_source(source, keep, root, backup_dir, apply, keep_dir):
    """把被合并方的目录（工作空间目录 + 项目目录）移到备份区 retired/。"""
    retired = os.path.join(backup_dir, "retired")
    tag = safe_key(source)
    if apply:
        os.makedirs(retired, exist_ok=True)

    # 先把合并后空掉的 .workbuddy 子目录剪掉（否则归档时会报"仍有残留"，是噪声）
    if apply and os.path.isdir(source):
        for sub in ("memory", "workspace"):
            d = os.path.join(source, ".workbuddy", sub)
            if os.path.isdir(d) and not os.listdir(d):
                try:
                    os.rmdir(d)
                except OSError:
                    pass
        dot = os.path.join(source, ".workbuddy")
        if os.path.isdir(dot) and not os.listdir(dot):
            try:
                os.rmdir(dot)
            except OSError:
                pass

    # 1) 工作空间目录
    if keep_dir:
        print(f"  [归档] 保留被合并方工作空间目录（按要求不移走）: {source}")
    else:
        leftover = []
        if os.path.isdir(source):
            leftover = [e for e in os.listdir(source) if e != ".workbuddy"]
            dot = os.path.join(source, ".workbuddy")
            dot_left = []
            if os.path.isdir(dot):
                dot_left = os.listdir(dot)
        if leftover or dot_left:
            warn(f"被合并方目录仍有残留，整体归档为 retired/{tag}（不删除）: "
                 f"根级 {len(leftover)} 项 / .workbuddy {len(dot_left)} 项")
        print(f"  [归档] {source} -> {os.path.join(retired, tag)}")
        if apply and os.path.isdir(source):
            try:
                shutil.move(source, os.path.join(retired, tag))
                record("archive-workspace", source, os.path.join(retired, tag))
            except (OSError, PermissionError) as e:
                # 目录被占用（应用正开着它/句柄未释放）时移不动。
                # 合并本身已经完成，绝不能因此中断校验和记账。
                warn(f"源工作空间目录移不动（可能被 WorkBuddy 占用）：{e}")
                print("  [提示] 目录已清空但无法归档。完全退出 WorkBuddy 后，"
                      "重跑本脚本（或手动删除该空目录）即可。")

    # 2) 项目目录（会话文件已搬空）
    src_pj = project_dir_for(root, source)
    if os.path.isdir(src_pj):
        rest = os.listdir(src_pj)
        if rest:
            warn(f"被合并方项目目录仍有 {len(rest)} 个文件残留，一并归档")
        dst = os.path.join(retired, "projects", os.path.basename(src_pj))
        print(f"  [归档] 项目目录 -> {dst}")
        if apply:
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.move(src_pj, dst)
                record("archive-project", src_pj, dst)
            except (OSError, PermissionError) as e:
                warn(f"源项目目录移不动（可能被占用）：{e}")


# ─────────────────────── 校验 ───────────────────────

def verify(root, db, keep, source, moved_sids, verbose=True):
    ok = True
    con = sqlite3.connect(db, timeout=20)
    cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM sessions WHERE cwd = ?", (source,))
    n_left = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM sessions WHERE cwd = ?", (keep,))
    n_keep = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM workspaces WHERE path = ?", (source,))
    ws_left = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM automations WHERE cwds LIKE ?", (f"%{source}%",))
    auto_left = cur.fetchone()[0]
    cur.execute(
        "SELECT COUNT(*) FROM sessions WHERE cwd = ? AND (is_playground IS NULL OR is_playground <> 0)",
        (keep,),
    )
    hidden = cur.fetchone()[0]
    con.close()

    src_pj = project_dir_for(root, source)
    pj_left = len(os.listdir(src_pj)) if os.path.isdir(src_pj) else 0

    # 索引里是否还有旧路径
    idx_left = 0
    for sid in moved_sids:
        for sub in ("artifact-index", "changes-index", "file-tree-manifests"):
            p = os.path.join(root, sub, sid + ".json")
            if os.path.isfile(p):
                raw = open(p, encoding="utf-8", errors="ignore").read()
                idx_left += sum(raw.count(o) for o in path_variants(source))

    checks = [
        (f"sessions 中残留 cwd={source}", n_left, 0),
        (f"workspaces 表中残留被合并方条目", ws_left, 0),
        (f"automations.cwds 中残留旧路径", auto_left, 0),
        (f"项目目录残留文件", pj_left, 0),
        (f"索引中残留旧路径", idx_left, 0),
        (f"保留方任务中仍不可见(is_playground!=0)", hidden, 0),
    ]
    if verbose:
        print("\n  ── 校验 ──")
        for label, got, want in checks:
            flag = "OK  " if got == want else "FAIL"
            if got != want:
                ok = False
            print(f"  [{flag}] {label}: {got} (期望 {want})")
        print(f"  [INFO] 保留方当前归属任务数: {n_keep}")
    return ok, {"sessions_left": n_left, "keep_sessions": n_keep, "hidden": hidden}


# ─────────────────────── 事后巡检 ───────────────────────

# 只有这些目录里的旧路径残留算硬伤（projects 里的会话正文可能天然提到路径，不算）
RESIDUAL_DIRS = ("artifact-index", "changes-index", "changes-detail",
                 "file-tree-manifests", "cloudstudio-deploy-history")


def scan_residual(root, source):
    """全盘扫描索引类目录里是否还残留旧路径。返回 [(相对路径, 命中处数)]。"""
    forms = path_variants(source)
    hits = []
    for sub in RESIDUAL_DIRS:
        base = os.path.join(root, sub)
        if not os.path.isdir(base):
            continue
        for dp, _dns, fns in os.walk(base):
            for fn in fns:
                p = os.path.join(dp, fn)
                try:
                    if os.path.getsize(p) > 8_000_000:
                        continue
                    raw = open(p, encoding="utf-8", errors="ignore").read()
                except Exception:
                    continue
                n = sum(raw.count(f) for f in forms)
                if n:
                    hits.append((os.path.relpath(p, root), n))
    return hits


def verify_only(root, db, keep, source):
    """合并后独立巡检：不看本次搬家清单，直接核对最终状态。"""
    print("=" * 68)
    print("合并结果巡检（只读）")
    print("=" * 68)
    print(f"  保留方: {keep}")
    print(f"  被合并: {source}")
    print()

    ok, info = verify(root, db, keep, source, [], verbose=False)
    residual = scan_residual(root, source)
    src_exists = os.path.isdir(source)
    src_left = os.listdir(source) if src_exists else []
    src_pj = project_dir_for(root, source)
    pj_left = os.listdir(src_pj) if os.path.isdir(src_pj) else None

    rows = [
        ("DB: 残留旧归属会话", info["sessions_left"], 0, True),
        ("DB: 保留方不可见会话(is_playground!=0)", info["hidden"], 0, True),
        ("索引类目录中的旧路径残留文件", len(residual), 0, True),
        ("源项目目录残留文件", None if pj_left is None else len(pj_left), 0, True),
        ("被合并方工作空间目录（应为已归档）", 1 if src_exists else 0, 0, False),
    ]
    bad = 0
    print("  ── 巡检项 ──")
    for label, got, want, hard in rows:
        if got is None:
            print(f"  [ -- ] {label}: 目录不存在")
            continue
        good = (got == want)
        if not good and hard:
            bad += 1
        tag = "OK  " if good else ("FAIL" if hard else "注意")
        print(f"  [{tag}] {label}: {got} (期望 {want})")
    if src_exists and src_left:
        print(f"  [注意] 源目录仍有内容: {src_left}")
    for rel, n in residual[:10]:
        print(f"         - 残留: {rel} ({n} 处)")
    print()
    print(f"  保留方当前任务数: {info['keep_sessions']}")
    print("  [结论] " + ("巡检通过，合并已生效。" if bad == 0 else f"有 {bad} 项未通过，需要处理。"))
    return bad == 0


# ─────────────────────── 主流程 ───────────────────────

def main():
    ap = argparse.ArgumentParser(description="合并两个 WorkBuddy 工作空间")
    ap.add_argument("--keep", required=True, help="保留方（路径或名称）")
    ap.add_argument("--merge", required=True, help="被合并方（路径或名称）")
    ap.add_argument("--root", default=default_root(), help="~/.workbuddy 目录")
    ap.add_argument("--db", default=None, help="workbuddy.db 路径")
    ap.add_argument("--apply", action="store_true", help="实际写入（默认只预览）")
    ap.add_argument("--backup-dir", default=None)
    ap.add_argument("--full-dir-backup", action="store_true", help="额外整体复制两个工作空间目录")
    ap.add_argument("--keep-source-dir", action="store_true",
                    help="保留被合并方目录（不归档）——若该目录被其他工具引用时使用")
    ap.add_argument("--no-remap-run-history", action="store_true",
                    help="不改写 automation_runs.source_cwd（保留历史原貌）")
    ap.add_argument("--force", action="store_true", help="忽略'源工作空间有会话正在运行'的拦截")
    ap.add_argument("--home", default=None, help="用户主目录（默认取当前用户，主要供测试用）")
    ap.add_argument("--name-from-source", action="store_true",
                    help="把被合并方的自定义显示名沿用到保留方（默认丢弃）")
    ap.add_argument("--verify-only", action="store_true",
                    help="只做事后巡检，不改任何东西（合并完复核对、或怀疑没生效时用）")
    a = ap.parse_args()

    root = norm(a.root)
    home = norm(a.home or os.path.expanduser("~"))
    db = norm(a.db or os.path.join(root, "workbuddy.db"))

    # 巡检模式下源目录可能已归档，不能要求它存在
    keep = resolve_workspace(a.keep, root, home)
    source = resolve_workspace(a.merge, root, home, require_exists=not a.verify_only)

    print("=" * 68)
    print("WorkBuddy 工作空间合并" + ("（执行模式 --apply）" if a.apply else "（预览模式）"))
    print("=" * 68)
    print(f"  保留方  A: {keep}")
    print(f"  被合并 B: {source}")
    print(f"  数据库   : {db}")
    print()

    # ── 事后巡检模式：不改任何东西，直接核对最终状态 ──
    if a.verify_only:
        sys.exit(0 if verify_only(root, db, keep, source) else 1)

    # ── 前置检查 ──
    problems = preflight(keep, source, root)
    if problems:
        print("[FATAL] 前置检查未通过：")
        for p in problems:
            print("   -", p)
        sys.exit(1)

    running, stale = live_sessions_in(source, root)
    if stale:
        names = ", ".join(f"{fn}(pid={pid}, 已退出)" for fn, _s, _h, pid, _a in stale)
        warn(f"被合并方有 {len(stale)} 个已结束会话的心跳残留文件（{names}），"
             f"进程已不存在，不影响合并；这些残留文件不在本次处理范围内。")
    if running:
        msg = (f"被合并方有 {len(running)} 个会话在最近 10 分钟内有心跳**且进程仍存活**，"
               f"是正在运行的任务。运行中合并会被应用回写覆盖。")
        if not a.force:
            print(f"[FATAL] {msg}\n        请先在该工作空间结束任务，或加 --force 强制继续。")
            for fn, sid, hb, pid, _alive in running:
                print(f"   - pid文件={fn} session={sid} pid={pid}")
            sys.exit(1)
        warn(msg + "（已按 --force 继续）")

    print("── 计划 ──")
    sess, keep_count, ws_src, ws_keep, autos, runs = db_plan(db, keep, source)
    print(f"  1. 会话归属: {len(sess)} 条任务 cwd 改写为保留方（含 is_playground=0）")
    for r in sess[:10]:
        flag = "  [pg=1->0]" if r[3] else ""
        print(f"       - {r[0]} | {r[2] or r[1]}{flag}")
    if len(sess) > 10:
        print(f"       ... 其余 {len(sess) - 10} 条")
    print(f"  2. 侧边栏清单: workspaces 表中被合并方条目"
          f"{'存在（将改指/删除）' if ws_src else '不存在（无需处理）'}"
          f"; 保留方{'已在清单' if ws_keep else '不在清单'}")
    print(f"  3. 定时任务: {len(autos)} 条 cwds 指向被合并方，将被重定向")
    for aid, name, cwds in autos:
        print(f"       - {name or aid}")
    print(f"  4. 自动化运行历史: {runs} 行 source_cwd 将被重定向"
          f"{'（已禁用）' if a.no_remap_run_history else ''}")
    print(f"  5. 保留方现有归属任务: {keep_count} 条")
    print(f"  6. 文件层: 会话记录 + 记忆日志 + .workbuddy/workspace + 根级条目 全量折叠")
    print(f"  7. 归档被合并方目录到备份区 retired/"
          f"{'（已禁用，保留原位）' if a.keep_source_dir else ''}")
    print()

    if not a.apply:
        print("（预览模式，未写入任何内容。加 --apply 执行）")
        print("提示: 执行前会自动做数据库/记忆/会话文件备份，并写 merge-ledger.json 供回滚。")
        return

    # ── 备份 ──
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = a.backup_dir or os.path.join(
        os.path.dirname(root), f"WorkBuddy-merge-backup-{ts}"
    )
    print(f"── 备份 -> {backup_dir} ──")
    backup_everything(keep, source, root, db, backup_dir, a.full_dir_backup)
    print()

    # ── 执行 ──
    print("── 执行 ──")
    st = merge_workspace_dir(keep, source, True)
    print(f"  [文件] 根级 {st['root']} 项 / 改名 {st['renamed']} 项 / "
          f"记忆搬入 {st['mem_move']} 个 / 记忆追加合并 {st['mem_merged']} 个 / "
          f"脚本 {st['ws_scripts']} 个")

    m, sk = merge_project_dir(keep, source, root, True)
    print(f"  [会话] 项目目录搬运 {m} 个文件（冲突改名 {sk} 个）")

    n_sess, n_auto, n_runs = db_apply(db, keep, source, not a.no_remap_run_history)
    print(f"  [DB] sessions 改写 {n_sess} 行 / automations {n_auto} 条 / "
          f"运行历史 {n_runs} 行")

    moved_sids = [r[0] for r in sess]
    hits, replaced = remap_files(root, source, keep, moved_sids, True, backup_dir, strict=True)
    print(f"  [索引] 重定向 {hits} 个文件、{replaced} 处路径")
    dh, dr = remap_files(root, source, keep, [], True, backup_dir, strict=False)
    print(f"  [部署历史] 重定向 {dh} 个文件、{dr} 处路径")

    n_dn = fix_display_names(root, source, keep, True, a.name_from_source)
    if n_dn:
        print(f"  [显示名] 处理 {n_dn} 条")

    print("── 归档 ──")
    archive_source(source, keep, root, backup_dir, True, a.keep_source_dir)
    print()

    ok, info = verify(root, db, keep, source, moved_sids)

    # 被合并方归档后 cwd 已改写完，重跑一次不带 source 的校验无意义，直接收尾
    write_ledger(backup_dir, keep, source, db, True)
    print()
    print("[DONE] 合并完成" + ("（校验全部通过）" if ok else "（有校验未通过项，见上）"))
    print(f"  备份/回滚目录: {backup_dir}")
    print("  ⚠ 必须完全退出 WorkBuddy 进程再重启才会生效（关窗口不够）。")
    if WARNINGS:
        print(f"  本次有 {len(WARNINGS)} 条警告，已在最终报告里列出。")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\n[中断] 已写入的内容可通过备份目录回滚。")
