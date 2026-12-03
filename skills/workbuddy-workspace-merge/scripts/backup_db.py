#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""安全备份 WorkBuddy 数据库（使用 sqlite 在线备份 API）。

应用运行中直接 cp .db 可能拿到不一致快照，必须用 backup API。

用法:
    python backup_db.py --db <workbuddy.db> --out <备份目录>
"""
import argparse
import os
import shutil
import sqlite3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, help="workbuddy.db 路径")
    ap.add_argument("--out", required=True, help="备份输出目录")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    dst = os.path.join(a.out, os.path.basename(a.db))

    con = sqlite3.connect(a.db, timeout=20)
    bck = sqlite3.connect(dst)
    try:
        with bck:
            con.backup(bck)
    finally:
        bck.close()
        con.close()

    print(f"[OK] 数据库备份: {dst}  ({os.path.getsize(dst)} 字节)")

    for suf in ("-wal", "-shm"):
        p = a.db + suf
        if os.path.exists(p):
            shutil.copy2(p, dst + suf)
            print(f"[OK] 附带备份: {suf}")


if __name__ == "__main__":
    main()
