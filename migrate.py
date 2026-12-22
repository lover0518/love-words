# -*- coding: utf-8 -*-
"""把旧版 data/rooms.json 迁移到 SQLite（data/app.db）。

用法：python migrate.py
说明：server.py 启动时若 SQLite 为空会自动执行迁移；本脚本用于手动/强制迁移。
      默认只补充 SQLite 中尚不存在的房间，不会覆盖已有数据。
"""

import json
import os
import sqlite3
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR") or os.path.join(BASE_DIR, "data")
DATA_FILE = os.path.join(DATA_DIR, "rooms.json")
DB_FILE = os.path.join(DATA_DIR, "app.db")


def main():
    if not os.path.exists(DATA_FILE):
        print(f"未找到旧存档 {DATA_FILE}，无需迁移。")
        return

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not data:
        print("rooms.json 为空，无需迁移。")
        return

    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS rooms ("
        "code TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at INTEGER NOT NULL)"
    )
    existing = {row[0] for row in conn.execute("SELECT code FROM rooms").fetchall()}
    added = 0
    ts = int(time.time())
    with conn:
        for code, room in data.items():
            if code in existing:
                continue
            conn.execute(
                "INSERT INTO rooms(code, data, updated_at) VALUES (?, ?, ?)",
                (code, json.dumps(room, ensure_ascii=False), ts),
            )
            added += 1
    conn.close()
    print(f"迁移完成：共 {len(data)} 个房间，新导入 {added} 个，已保存到 {DB_FILE}")
    print("旧文件 rooms.json 已保留作备份，确认无误后可自行删除。")


if __name__ == "__main__":
    main()
