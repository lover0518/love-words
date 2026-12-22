# -*- coding: utf-8 -*-
"""单词小情书 · 情侣异地背单词 App 服务端

仅依赖 Python 标准库：HTTP API + SSE 实时同步 + SQLite 单文件持久化。
运行：python server.py [PORT]
"""

import json
import os
import queue
import random
import re
import secrets
import socket
import sqlite3
import sys
import threading
import time
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from words import (
    CHEER_MESSAGES,
    EXAM_LABELS,
    FOCUS_ACHIEVEMENTS,
    LOVE_LETTERS,
    LOVE_SENTENCES,
    MILESTONE_REWARDS,
    WORDS,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, "web")
DATA_DIR = os.environ.get("DATA_DIR") or os.path.join(BASE_DIR, "data")
DATA_FILE = os.path.join(DATA_DIR, "rooms.json")  # 旧版存档，仅用于迁移
DB_FILE = os.path.join(DATA_DIR, "app.db")

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
WORD_MAP = {
    exam: {item[0]: item for item in items}
    for exam, items in WORDS.items()
}
WORD_IDS = {exam: [item[0] for item in items] for exam, items in WORDS.items()}
MEANINGS = {exam: sorted({item[3] for item in items}) for exam, items in WORDS.items()}

# 生词本间隔复习：10 分钟、1 天、3 天、7 天
REVIEW_INTERVALS = [10 * 60, 24 * 3600, 3 * 24 * 3600, 7 * 24 * 3600]
REVIEW_LABELS = ["10 分钟后", "1 天后", "3 天后", "7 天后"]

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json",
}


def today_str():
    return datetime.now().strftime("%Y-%m-%d")


def week_start_str():
    d = date.today()
    return (d - timedelta(days=d.weekday())).strftime("%Y-%m-%d")


def now_ts():
    return int(time.time())


def word_payload(exam, word_id):
    item = WORD_MAP[exam].get(word_id)
    if not item:
        return None
    love = LOVE_SENTENCES.get(word_id, ("", "", ""))
    return {
        "id": item[0],
        "phonetic": item[1],
        "pos": item[2],
        "meaning": item[3],
        "example": item[4],
        "exampleCn": item[5],
        "loveExample": love[0],
        "loveCn": love[1],
        "mnemonic": love[2],
    }


class RoomStore:
    def __init__(self):
        self.lock = threading.RLock()
        self.rooms = {}
        # subscribers[(code, member_id)] = set of queues
        self.subscribers = {}
        self.load()

    def _connect_db(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        conn = sqlite3.connect(DB_FILE)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS rooms ("
            "code TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at INTEGER NOT NULL)"
        )
        conn.commit()
        return conn

    def load(self):
        """启动时自动建表并读取 SQLite；若库为空且存在旧 rooms.json 则自动迁移。"""
        try:
            conn = self._connect_db()
            rows = conn.execute("SELECT code, data FROM rooms").fetchall()
            conn.close()
            loaded = {}
            for code, raw in rows:
                try:
                    loaded[code] = json.loads(raw)
                except Exception as exc:
                    print(f"[warn] 房间 {code} 数据损坏，已跳过：{exc}", flush=True)
            self.rooms = loaded
            if not self.rooms and os.path.exists(DATA_FILE):
                self._migrate_from_json()
        except Exception as exc:
            print(f"[warn] 读取 SQLite 失败，将使用空数据：{exc}", flush=True)

    def _migrate_from_json(self):
        """把旧版 rooms.json 导入 SQLite（仅在 SQLite 为空时自动执行）。"""
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data:
                self.rooms = data
                self.save()
                print(f"[info] 已自动迁移 rooms.json 中 {len(data)} 个房间到 {DB_FILE}", flush=True)
        except Exception as exc:
            print(f"[warn] 迁移 rooms.json 失败：{exc}", flush=True)

    def save(self):
        """把内存中的房间数据事务性写入 SQLite（保持原有 self.rooms 逻辑不变）。"""
        conn = self._connect_db()
        ts = now_ts()
        try:
            with conn:
                for code, room in self.rooms.items():
                    conn.execute(
                        "INSERT INTO rooms(code, data, updated_at) VALUES (?, ?, ?) "
                        "ON CONFLICT(code) DO UPDATE SET data=excluded.data, "
                        "updated_at=excluded.updated_at",
                        (code, json.dumps(room, ensure_ascii=False), ts),
                    )
        finally:
            conn.close()

    # ---------- 房间与成员 ----------

    def new_code(self):
        while True:
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
            if code not in self.rooms:
                return code

    def create_room(self, nickname, exam, daily_goal):
        with self.lock:
            code = self.new_code()
            member = self._make_member(nickname, exam, daily_goal)
            self.rooms[code] = {
                "code": code,
                "createdAt": now_ts(),
                "members": {member["id"]: member},
                "cheerLog": [],
                "notes": [],
                "focusTogether": None,
                "togetherSessions": [],
                "focusAchievements": [],
                "quizzes": {},
                "quizLog": [],
            }
            self.save()
            return code, member

    def join_room(self, code, nickname, exam, daily_goal):
        with self.lock:
            room = self.rooms.get(code)
            if not room:
                return None, "房间不存在，请检查房间码"
            if len(room["members"]) >= 2:
                return None, "这个房间已经住满两个人啦"
            member = self._make_member(nickname, exam, daily_goal)
            room["members"][member["id"]] = member
            self.save()
            self.broadcast(code)
            return member, None

    @staticmethod
    def _make_member(nickname, exam, daily_goal):
        return {
            "id": secrets.token_hex(6),
            "token": secrets.token_urlsafe(18),
            "nickname": nickname,
            "exam": exam,
            "dailyGoal": daily_goal,
            "daily": {},
            "studied": {},
            "checkedInDates": [],
            "streak": 0,
            "rewards": [],
            "cheersSent": 0,
            "cheersReceived": 0,
            "wordBook": {},
            "focusSessions": [],
            "focusActive": None,
            "dailyQuizDone": {},
            "quizScores": [],
        }

    def auth(self, code, member_id, token):
        with self.lock:
            room = self.rooms.get(code)
            if not room:
                return None, None
            member = room["members"].get(member_id)
            if not member or not secrets.compare_digest(member.get("token", ""), token or ""):
                return None, None
            return room, member

    # ---------- 统计与快照 ----------

    @staticmethod
    def active_focus(room, member):
        af = member.get("focusActive")
        if not af:
            return None
        info = {
            "id": af["id"],
            "type": af.get("type", "solo"),
            "duration": af["duration"],
            "startedTs": af["startedTs"],
            "elapsedSec": max(0, now_ts() - af["startedTs"]),
            "wordsStudied": max(0, len(member["daily"].get(af.get("date", today_str()), [])) - af.get("wordsAtStart", 0)),
            "groupId": af.get("groupId"),
        }
        if af.get("type") == "together":
            ft = room.get("focusTogether") or {}
            info["status"] = ft.get("status", "running")
            info["partnerId"] = next((m for m in ft.get("participants", []) if m != member["id"]), None)
        return info

    @classmethod
    def focus_stats(cls, room, member):
        tc = today_str()
        ws = week_start_str()
        sessions = member.get("focusSessions", [])
        today_min = sum(s["minutes"] for s in sessions if s.get("date") == tc)
        week_min = sum(s["minutes"] for s in sessions if s.get("date", "") >= ws)
        total_min = sum(s["minutes"] for s in sessions)
        together_min = sum(s["minutes"] for s in sessions if s.get("type") == "together")
        return {
            "todayMinutes": today_min,
            "weekMinutes": week_min,
            "totalMinutes": total_min,
            "togetherMinutes": together_min,
            "sessions": sessions[-10:],
            "active": cls.active_focus(room, member),
        }

    @classmethod
    def stats(cls, room, member):
        tc = today_str()
        exam = member["exam"]
        bank_len = len(WORD_IDS[exam])
        studied = member["studied"]
        mastered = sum(1 for v in studied.values() if v.get("known"))
        today_count = len(member["daily"].get(tc, []))
        ts = now_ts()
        book = []
        for wid, info in member.get("wordBook", {}).items():
            book.append({
                "id": wid,
                "stage": info.get("stage", 0),
                "dueTs": info.get("dueTs", 0),
                "dueNow": info.get("dueTs", 0) <= ts,
            })
        book.sort(key=lambda x: x["dueTs"])
        pending_quizzes = [
            {"id": qid, "kind": q["kind"], "fromName": q.get("fromName", "TA"), "count": len(q["questions"])}
            for qid, q in (room.get("quizzes") or {}).items()
            if q.get("to") == member["id"] and q.get("status") == "pending"
        ]
        return {
            "nickname": member["nickname"],
            "exam": exam,
            "examLabel": EXAM_LABELS[exam],
            "dailyGoal": member["dailyGoal"],
            "todayCount": today_count,
            "todayGoalReached": tc in member["checkedInDates"],
            "totalStudied": len(studied),
            "totalMastered": mastered,
            "totalWords": bank_len,
            "totalPercent": round(mastered * 100 / bank_len) if bank_len else 0,
            "streak": member["streak"],
            "cheersSent": member["cheersSent"],
            "cheersReceived": member["cheersReceived"],
            "rewards": member["rewards"][-60:],
            "studiedIds": list(studied.keys()),
            "unknownIds": [k for k, v in studied.items() if not v.get("known")],
            "wordBook": book,
            "dueWordBookCount": sum(1 for b in book if b["dueNow"]),
            "focus": cls.focus_stats(room, member),
            "dailyQuizDone": member.get("dailyQuizDone", {}).get(tc),
            "quizScores": member.get("quizScores", [])[-10:],
            "pendingQuizzes": pending_quizzes,
            "notesReceived": sum(1 for n in room.get("notes", []) if n.get("to") == member["id"]),
        }

    def snapshot(self, code, member_id=None):
        with self.lock:
            room = self.rooms.get(code)
            if not room:
                return None
            ids = list(room["members"].keys())
            partner_id = None
            if member_id in ids:
                partner_id = next((m for m in ids if m != member_id), None)
            online = sorted({mid for (c, mid), qs in self.subscribers.items() if c == code and qs})
            couple_focus = sum(
                sum(s["minutes"] for s in m.get("focusSessions", []))
                for m in room["members"].values()
            )
            couple_today_focus = sum(
                sum(s["minutes"] for s in m.get("focusSessions", []) if s.get("date") == today_str())
                for m in room["members"].values()
            )
            ft = room.get("focusTogether")
            ft_info = None
            if ft:
                ft_info = {
                    "id": ft["id"],
                    "status": ft["status"],
                    "duration": ft["duration"],
                    "initiatorId": ft["initiatorId"],
                    "initiatorName": room["members"].get(ft["initiatorId"], {}).get("nickname", "TA"),
                    "participants": ft["participants"],
                    "startedTs": ft.get("startedTs", 0),
                    "elapsedSec": max(0, now_ts() - ft["startedTs"]) if ft.get("startedTs") else 0,
                }
            return {
                "code": code,
                "serverTs": now_ts(),
                "me": member_id if member_id in ids else None,
                "partnerId": partner_id,
                "online": online,
                "members": {mid: self.stats(room, m) for mid, m in room["members"].items()},
                "cheerLog": room["cheerLog"][-12:],
                "notes": room.get("notes", [])[-30:],
                "coupleFocusMinutes": couple_focus,
                "coupleTodayFocusMinutes": couple_today_focus,
                "togetherFocusMinutes": sum(s["minutes"] for s in room.get("togetherSessions", [])),
                "focusTogether": ft_info,
                "focusAchievements": room.get("focusAchievements", []),
                "quizLog": room.get("quizLog", [])[-12:],
            }

    # ---------- 背单词 / 情话例句 ----------

    def answer(self, code, member, word_id, known):
        exam = member["exam"]
        if word_id not in WORD_MAP[exam]:
            return None, "这个词不在你的词库里哦"
        tc = today_str()
        with self.lock:
            room = self.rooms[code]
            member["studied"][word_id] = {"known": bool(known), "ts": now_ts()}
            day_words = member["daily"].setdefault(tc, [])
            if word_id not in day_words:
                day_words.append(word_id)

            if not known:
                # 模糊/不认识 → 自动进入生词本，10 分钟后复习
                book = member.setdefault("wordBook", {})
                book[word_id] = {
                    "stage": 0,
                    "dueTs": now_ts() + REVIEW_INTERVALS[0],
                    "addedTs": book.get(word_id, {}).get("addedTs", now_ts()),
                    "lastTs": now_ts(),
                }

            new_rewards = self._check_checkin(room, member, tc)
            self.save()
            self.broadcast(code, {"type": "answer", "memberId": member["id"], "wordId": word_id})
            return {"known": bool(known), "newRewards": new_rewards}, None

    def send_note(self, code, member, word_id):
        """把当前单词的情话例句发给 TA。"""
        exam = member["exam"]
        if word_id not in WORD_MAP[exam]:
            return None, "这个词不在你的词库里哦"
        with self.lock:
            room = self.rooms[code]
            partner = next((m for mid, m in room["members"].items() if mid != member["id"]), None)
            if not partner:
                return None, "等 TA 加入房间后，就可以把情话例句发给 TA 啦"
            w = word_payload(exam, word_id)
            note = {
                "id": secrets.token_hex(4),
                "from": member["id"],
                "fromName": member["nickname"],
                "to": partner["id"],
                "wordId": word_id,
                "word": w["id"],
                "phonetic": w["phonetic"],
                "pos": w["pos"],
                "meaning": w["meaning"],
                "loveExample": w["loveExample"],
                "loveCn": w["loveCn"],
                "mnemonic": w["mnemonic"],
                "ts": now_ts(),
                "date": today_str(),
            }
            room.setdefault("notes", []).append(note)
            room["notes"] = room["notes"][-60:]
            self.save()
            self.broadcast(code, {"type": "note", "event": note})
            return note, None

    def _check_checkin(self, room, member, tc):
        """达成每日目标后打卡，并解锁情话与里程碑奖励。"""
        earned = []
        checked = member["checkedInDates"]
        if len(member["daily"].get(tc, [])) < member["dailyGoal"] or tc in checked:
            return earned

        checked.append(tc)
        checked.sort()
        ordinals = {datetime.strptime(d, "%Y-%m-%d").toordinal() for d in checked}
        cursor = datetime.strptime(tc, "%Y-%m-%d").toordinal()
        streak = 0
        while cursor in ordinals:
            streak += 1
            cursor -= 1
        member["streak"] = streak

        title, body = LOVE_LETTERS[(len(checked) + sum(ord(c) for c in member["id"])) % len(LOVE_LETTERS)]
        daily_reward = {
            "id": f"daily:{tc}",
            "type": "daily",
            "icon": "💌",
            "title": title,
            "body": body,
            "date": tc,
            "streak": streak,
        }
        member["rewards"].append(daily_reward)
        earned.append(daily_reward)

        for days, (icon, m_title, m_body) in MILESTONE_REWARDS.items():
            rid = f"milestone:{days}"
            if streak >= days and not any(r["id"] == rid for r in member["rewards"]):
                reward = {
                    "id": rid,
                    "type": "milestone",
                    "days": days,
                    "icon": icon,
                    "title": m_title,
                    "body": m_body,
                    "date": tc,
                    "streak": streak,
                }
                member["rewards"].append(reward)
                earned.append(reward)

        self.broadcast(
            room["code"],
            {"type": "checkin", "memberId": member["id"], "streak": streak, "rewards": len(earned)},
        )
        return earned

    def set_goal(self, code, member, goal):
        with self.lock:
            member["dailyGoal"] = goal
            self.save()
            self.broadcast(code, {"type": "goal_changed", "memberId": member["id"]})

    def cheer(self, code, member, message=None):
        with self.lock:
            room = self.rooms[code]
            partner = next((m for mid, m in room["members"].items() if mid != member["id"]), None)
            text = (message or "").strip()[:80] or secrets.choice(CHEER_MESSAGES)
            member["cheersSent"] += 1
            entry = {
                "id": secrets.token_hex(4),
                "from": member["id"],
                "fromName": member["nickname"],
                "to": partner["id"] if partner else None,
                "message": text,
                "ts": now_ts(),
            }
            if partner:
                partner["cheersReceived"] += 1
            room["cheerLog"].append(entry)
            room["cheerLog"] = room["cheerLog"][-50:]
            self.save()
            self.broadcast(code, {"type": "cheer", "event": entry})
            return entry

    # ---------- 生词本间隔复习 ----------

    def review_word(self, code, member, word_id, remembered):
        if word_id not in WORD_MAP[member["exam"]]:
            return None, "这个词不在你的词库里哦"
        with self.lock:
            room = self.rooms[code]
            book = member.setdefault("wordBook", {})
            if word_id not in book:
                return None, "这个词不在生词本里哦"
            cur = book[word_id]
            ts = now_ts()
            if remembered:
                stage = cur.get("stage", 0) + 1
                if stage >= len(REVIEW_INTERVALS):
                    book.pop(word_id, None)
                    member["studied"][word_id] = {"known": True, "ts": ts}
                    result = {"graduated": True, "stage": len(REVIEW_INTERVALS), "nextLabel": "已掌握 🎉"}
                else:
                    cur["stage"] = stage
                    cur["dueTs"] = ts + REVIEW_INTERVALS[stage]
                    cur["lastTs"] = ts
                    member["studied"][word_id] = {"known": True, "ts": ts}
                    result = {"graduated": False, "stage": stage, "nextLabel": REVIEW_LABELS[stage]}
            else:
                cur["stage"] = 0
                cur["dueTs"] = ts + REVIEW_INTERVALS[0]
                cur["lastTs"] = ts
                member["studied"][word_id] = {"known": False, "ts": ts}
                result = {"graduated": False, "stage": 0, "nextLabel": REVIEW_LABELS[0]}
            self.save()
            self.broadcast(code, {"type": "review", "memberId": member["id"], "wordId": word_id})
            return result, None

    # ---------- 专注计时 ----------

    def _check_focus_achievements(self, room, session_minutes):
        couple_total = sum(
            sum(s["minutes"] for s in m.get("focusSessions", []))
            for m in room["members"].values()
        )
        unlocked = []
        for mins, icon, title, body, mode in FOCUS_ACHIEVEMENTS:
            rid = f"focus:{mins}"
            if rid in room["focusAchievements"]:
                continue
            reached = (session_minutes >= mins) if mode == "single" else (couple_total >= mins)
            if not reached:
                continue
            room["focusAchievements"].append(rid)
            reward = {
                "id": rid,
                "type": "focus",
                "minutes": mins,
                "icon": icon,
                "title": title,
                "body": body,
                "date": today_str(),
            }
            for m in room["members"].values():
                m.setdefault("rewards", []).append(reward)
            unlocked.append(reward)
        if unlocked:
            self.broadcast(room["code"], {"type": "focus_achievement", "rewards": unlocked})
        return unlocked

    def focus_start(self, code, member, duration):
        with self.lock:
            if member.get("focusActive"):
                return None, "你已有一场专注在进行中哦"
            if (self.rooms[code].get("focusTogether") or {}).get("status") in ("waiting", "running"):
                return None, "正在一起专注中，先结束再单独计时吧"
            tc = today_str()
            member["focusActive"] = {
                "id": secrets.token_hex(5),
                "type": "solo",
                "duration": duration,
                "startedTs": now_ts(),
                "wordsAtStart": len(member["daily"].get(tc, [])),
                "date": tc,
            }
            self.save()
            self.broadcast(code, {"type": "focus_started", "memberId": member["id"], "duration": duration})
            return self.active_focus(self.rooms[code], member), None

    def focus_finish(self, code, member):
        with self.lock:
            room = self.rooms[code]
            af = member.get("focusActive")
            if not af or af.get("type") != "solo":
                return None, "当前没有进行中的单人专注"
            minutes = min(af["duration"], max(1, round((now_ts() - af["startedTs"]) / 60)))
            words = max(0, len(member["daily"].get(af.get("date", today_str()), [])) - af.get("wordsAtStart", 0))
            session = {
                "id": af["id"],
                "type": "solo",
                "minutes": minutes,
                "date": af.get("date", today_str()),
                "ts": now_ts(),
                "words": words,
            }
            member.setdefault("focusSessions", []).append(session)
            member["focusActive"] = None
            unlocked = self._check_focus_achievements(room, minutes)
            self.save()
            self.broadcast(code, {"type": "focus_finished", "memberId": member["id"], "minutes": minutes, "words": words})
            return {"session": session, "newAchievements": unlocked}, None

    def focus_cancel(self, code, member):
        with self.lock:
            if not member.get("focusActive"):
                return False
            member["focusActive"] = None
            self.save()
            self.broadcast(code, {"type": "focus_cancelled", "memberId": member["id"]})
            return True

    def together_start(self, code, member, duration):
        with self.lock:
            room = self.rooms[code]
            partner = next((m for mid, m in room["members"].items() if mid != member["id"]), None)
            if not partner:
                return None, "等 TA 加入房间后，就可以发起一起专注啦"
            if (room.get("focusTogether") or {}).get("status") in ("waiting", "running"):
                return None, "已经有一场一起专注进行中啦"
            if member.get("focusActive") or partner.get("focusActive"):
                return None, "请先结束单人专注，再发起一起专注"
            room["focusTogether"] = {
                "id": secrets.token_hex(5),
                "status": "waiting",
                "duration": duration,
                "initiatorId": member["id"],
                "participants": [member["id"]],
                "startedTs": 0,
                "createdTs": now_ts(),
            }
            self.save()
            self.broadcast(code, {"type": "together_started", "initiatorId": member["id"], "initiatorName": member["nickname"], "duration": duration})
            return room["focusTogether"], None

    def together_join(self, code, member):
        with self.lock:
            room = self.rooms[code]
            ft = room.get("focusTogether")
            if not ft or ft.get("status") != "waiting":
                return None, "当前没有等待加入的一起专注"
            if member["id"] == ft["initiatorId"]:
                return None, "你已发起这场专注，等 TA 加入就好啦"
            initiator = room["members"].get(ft["initiatorId"])
            if not initiator:
                return None, "发起方已离开房间"
            tc = today_str()
            ts = now_ts()
            ft["status"] = "running"
            ft["startedTs"] = ts
            ft["participants"] = [initiator["id"], member["id"]]
            for m in (initiator, member):
                m["focusActive"] = {
                    "id": ft["id"],
                    "type": "together",
                    "duration": ft["duration"],
                    "startedTs": ts,
                    "wordsAtStart": len(m["daily"].get(tc, [])),
                    "date": tc,
                    "groupId": ft["id"],
                }
            self.save()
            self.broadcast(code, {"type": "together_joined", "initiatorId": initiator["id"], "duration": ft["duration"]})
            return ft, None

    def together_finish(self, code, member):
        with self.lock:
            room = self.rooms[code]
            ft = room.get("focusTogether")
            if not ft or ft.get("status") != "running":
                return None, "当前没有进行中的一起专注"
            if member["id"] not in ft["participants"]:
                return None, "你不是这场一起专注的参与者哦"
            minutes = min(ft["duration"], max(1, round((now_ts() - ft["startedTs"]) / 60)))
            tc = today_str()
            words_map = {}
            for mid in ft["participants"]:
                m = room["members"].get(mid)
                if not m:
                    continue
                af = m.get("focusActive") or {}
                words_map[mid] = max(0, len(m["daily"].get(af.get("date", tc), [])) - af.get("wordsAtStart", 0))
                m["focusSessions"].append({
                    "id": secrets.token_hex(5),
                    "type": "together",
                    "minutes": minutes,
                    "date": af.get("date", tc),
                    "ts": now_ts(),
                    "words": words_map[mid],
                    "groupId": ft["id"],
                })
                m["focusActive"] = None
            room.setdefault("togetherSessions", []).append({
                "id": ft["id"],
                "minutes": minutes,
                "date": tc,
                "ts": now_ts(),
                "participants": ft["participants"],
                "words": words_map,
            })
            room["togetherSessions"] = room["togetherSessions"][-50:]
            room["focusTogether"] = None
            unlocked = self._check_focus_achievements(room, minutes)
            self.save()
            self.broadcast(code, {"type": "together_finished", "minutes": minutes, "words": words_map})
            return {"minutes": minutes, "words": words_map, "newAchievements": unlocked}, None

    def together_cancel(self, code, member):
        with self.lock:
            room = self.rooms[code]
            ft = room.get("focusTogether")
            if not ft or ft.get("status") not in ("waiting", "running"):
                return False
            if member["id"] not in ft["participants"]:
                return False
            for mid in ft["participants"]:
                m = room["members"].get(mid)
                if m and (m.get("focusActive") or {}).get("groupId") == ft["id"]:
                    m["focusActive"] = None
            room["focusTogether"] = None
            self.save()
            self.broadcast(code, {"type": "together_cancelled"})
            return True

    # ---------- 选择题复习 & 互相抽查 ----------

    def _make_questions(self, member, count=5):
        exam = member["exam"]
        ids = WORD_IDS[exam]
        studied = set(member["studied"].keys())
        book = list((member.get("wordBook") or {}).keys())
        pool = [w for w in book if w in WORD_MAP[exam]]
        pool += [w for w in ids if w in studied and w not in pool]
        pool += [w for w in ids if w not in pool]
        chosen = pool[:count] if len(pool) <= count else random.sample(pool, count)
        distractors = MEANINGS[exam]
        questions = []
        for wid in chosen:
            item = WORD_MAP[exam][wid]
            wrong = [m for m in distractors if m != item[3]]
            options = [item[3]] + random.sample(wrong, min(3, len(wrong)))
            random.shuffle(options)
            questions.append({
                "wordId": wid,
                "word": item[0],
                "phonetic": item[1],
                "options": options,
                "answerIndex": options.index(item[3]),
            })
        return questions

    def start_quiz(self, code, member, kind):
        with self.lock:
            room = self.rooms[code]
            tc = today_str()
            if kind == "daily":
                if member.get("dailyQuizDone", {}).get(tc) is not None:
                    return {"alreadyDone": True, "score": member["dailyQuizDone"][tc], "total": 5}, None
                if tc not in member["checkedInDates"]:
                    return None, "先完成今天的新词目标，再来做 5 道选择题复习哦 📖"
            quiz_id = secrets.token_hex(5)
            questions = self._make_questions(member, 5)
            room.setdefault("quizzes", {})[quiz_id] = {
                "id": quiz_id,
                "kind": kind,
                "from": member["id"],
                "fromName": member["nickname"],
                "to": member["id"],
                "status": "pending",
                "questions": questions,
                "createdAt": now_ts(),
            }
            # 只保留未完成的和最近的
            quizzes = room["quizzes"]
            if len(quizzes) > 12:
                for qid in list(quizzes.keys())[:-12]:
                    if quizzes[qid].get("status") == "done":
                        quizzes.pop(qid, None)
            self.save()
            return {"quizId": quiz_id, "kind": kind, "questions": questions, "count": len(questions)}, None

    def get_quiz(self, code, member, quiz_id):
        with self.lock:
            q = (self.rooms[code].get("quizzes") or {}).get(quiz_id)
            if not q or q.get("to") != member["id"]:
                return None, "没有找到这份抽查题"
            if q.get("status") != "pending":
                return None, "这份抽查题已经答过啦"
            return {"quizId": quiz_id, "kind": q["kind"], "fromName": q.get("fromName", "TA"), "questions": q["questions"]}, None

    def submit_quiz(self, code, member, quiz_id, answers):
        with self.lock:
            room = self.rooms[code]
            quizzes = room.setdefault("quizzes", {})
            q = quizzes.get(quiz_id)
            if not q or q.get("to") != member["id"]:
                return None, "没有找到这份选择题"
            if q.get("status") != "pending":
                return None, "这份选择题已经提交过啦"
            questions = q["questions"]
            score = 0
            details = []
            for i, ques in enumerate(questions):
                chosen = answers[i] if isinstance(answers, list) and i < len(answers) else -1
                try:
                    chosen = int(chosen)
                except (TypeError, ValueError):
                    chosen = -1
                correct = chosen == ques["answerIndex"]
                score += 1 if correct else 0
                w = word_payload(member["exam"], ques["wordId"])
                details.append({
                    "word": ques["word"],
                    "meaning": w["meaning"],
                    "chosen": chosen,
                    "correctIndex": ques["answerIndex"],
                    "correct": correct,
                    "loveExample": w["loveExample"],
                    "loveCn": w["loveCn"],
                })
            q["status"] = "done"
            q["score"] = score
            tc = today_str()
            if q["kind"] == "daily":
                member.setdefault("dailyQuizDone", {})[tc] = score
            member.setdefault("quizScores", []).append({
                "kind": q["kind"], "score": score, "total": len(questions), "date": tc, "ts": now_ts()
            })
            partner = room["members"].get(q.get("from"))
            log_entry = {
                "id": quiz_id,
                "kind": q["kind"],
                "fromName": q.get("fromName", "TA"),
                "toName": member["nickname"],
                "score": score,
                "total": len(questions),
                "date": tc,
                "ts": now_ts(),
            }
            room.setdefault("quizLog", []).append(log_entry)
            room["quizLog"] = room["quizLog"][-30:]
            self.save()
            recv_event = {
                "type": "quiz_result",
                "kind": q["kind"],
                "to": member["id"],
                "from": q.get("from"),
                "toName": member["nickname"],
                "fromName": q.get("fromName", "TA"),
                "score": score,
                "total": len(questions),
                "partner": partner["nickname"] if partner else "TA",
            }
            self.broadcast(code, recv_event)
            return {"score": score, "total": len(questions), "details": details}, None

    def challenge_quiz(self, code, member):
        with self.lock:
            room = self.rooms[code]
            partner = next((m for mid, m in room["members"].items() if mid != member["id"]), None)
            if not partner:
                return None, "等 TA 加入房间后，就可以互相出题抽查啦"
            pending = [
                q for q in (room.get("quizzes") or {}).values()
                if q.get("from") == member["id"] and q.get("to") == partner["id"] and q.get("status") == "pending"
            ]
            if pending:
                return None, "你出的上一份抽查题，TA 还没做完哦"
            quiz_id = secrets.token_hex(5)
            questions = self._make_questions(partner, 5)
            room.setdefault("quizzes", {})[quiz_id] = {
                "id": quiz_id,
                "kind": "challenge",
                "from": member["id"],
                "fromName": member["nickname"],
                "to": partner["id"],
                "status": "pending",
                "questions": questions,
                "createdAt": now_ts(),
            }
            self.save()
            self.broadcast(code, {
                "type": "quiz_challenge",
                "quizId": quiz_id,
                "from": member["id"],
                "fromName": member["nickname"],
                "to": partner["id"],
                "count": len(questions),
            })
            return {"quizId": quiz_id, "toName": partner["nickname"], "count": len(questions)}, None

    # ---------- SSE 实时推送 ----------

    def subscribe(self, code, member_id):
        q = queue.Queue(maxsize=20)
        with self.lock:
            self.subscribers.setdefault((code, member_id), set()).add(q)
        self.broadcast(code)
        return q

    def unsubscribe(self, code, member_id, q):
        with self.lock:
            subs = self.subscribers.get((code, member_id))
            if subs:
                subs.discard(q)
                if not subs:
                    self.subscribers.pop((code, member_id), None)
        self.broadcast(code)

    def broadcast(self, code, event=None):
        with self.lock:
            code_subs = [
                (mid, q)
                for (c, mid), qs in self.subscribers.items()
                if c == code
                for q in list(qs)
            ]
            if not code_subs:
                return
            online = sorted({mid for (c, mid), qs in self.subscribers.items() if c == code and qs})
            payloads = {}
            for mid, q in code_subs:
                if mid not in payloads:
                    snap = self.snapshot(code, mid)
                    if snap:
                        snap["online"] = online
                    payloads[mid] = json.dumps(
                        {"state": snap, "event": event}, ensure_ascii=False
                    )
                try:
                    q.put_nowait(payloads[mid])
                except queue.Full:
                    try:
                        q.get_nowait()
                        q.put_nowait(payloads[mid])
                    except queue.Empty:
                        pass


STORE = RoomStore()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "WordLoveLetter/2.0"

    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}", flush=True)

    # ---------- 基础响应方法 ----------

    def _send(self, status, body=b"", content_type="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, status, obj):
        self._send(status, json.dumps(obj, ensure_ascii=False))

    def _error(self, status, message):
        self._json(status, {"error": message})

    def _body(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > 65536:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return {}

    def _auth(self, code, query=None):
        mid = self.headers.get("X-Member-Id") or (query or {}).get("memberId", [""])[0]
        token = self.headers.get("X-Token") or (query or {}).get("token", [""])[0]
        return STORE.auth(code, mid, token)

    # ---------- 路由 ----------

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/api/words":
            exam = query.get("exam", ["cet4"])[0]
            if exam not in WORD_MAP:
                return self._error(400, "未知考试类型")
            return self._json(200, {"exam": exam, "words": [word_payload(exam, w) for w in WORD_IDS[exam]]})

        if path == "/api/rooms" and "code" in query:
            code = query["code"][0].upper()
            return self._json(200, {"exists": code in STORE.rooms, "members": len(STORE.rooms.get(code, {}).get("members", {}))})

        m = re.fullmatch(r"/api/rooms/([A-Z0-9]{4,10})", path)
        if m:
            code = m.group(1)
            room, member = self._auth(code, query)
            if not member:
                return self._error(401, "身份已失效，请重新加入房间")
            return self._json(200, {"state": STORE.snapshot(code, member["id"])})

        m = re.fullmatch(r"/api/rooms/([A-Z0-9]{4,10})/events", path)
        if m:
            return self._sse(m.group(1), query)

        m = re.fullmatch(r"/api/rooms/([A-Z0-9]{4,10})/quiz", path)
        if m:
            room, member = self._auth(m.group(1), query)
            if not member:
                return self._error(401, "身份已失效，请重新加入房间")
            if "quizId" in query:
                result, err = STORE.get_quiz(m.group(1), member, query["quizId"][0])
            else:
                result, err = STORE.start_quiz(m.group(1), member, query.get("kind", ["daily"])[0])
            if err:
                return self._error(400, err)
            return self._json(200, result)

        return self._static(path)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._body()

        if path == "/api/rooms":
            nickname = str(body.get("nickname") or "").strip()[:16] or "小可爱"
            exam = body.get("exam") if body.get("exam") in WORD_MAP else "cet4"
            goal = self._valid_goal(body.get("dailyGoal", 20))
            code, member = STORE.create_room(nickname, exam, goal)
            return self._json(200, {"code": code, "memberId": member["id"], "token": member["token"], "state": STORE.snapshot(code, member["id"])})

        if path == "/api/rooms/join":
            code = str(body.get("code") or "").strip().upper()
            nickname = str(body.get("nickname") or "").strip()[:16] or "小可爱"
            exam = body.get("exam") if body.get("exam") in WORD_MAP else "cet4"
            goal = self._valid_goal(body.get("dailyGoal", 20))
            member, err = STORE.join_room(code, nickname, exam, goal)
            if err:
                return self._error(400, err)
            return self._json(200, {"code": code, "memberId": member["id"], "token": member["token"], "state": STORE.snapshot(code, member["id"])})

        m = re.fullmatch(r"/api/rooms/([A-Z0-9]{4,10})/([a-z_/-]+)", path)
        if m:
            code, action = m.group(1), m.group(2)
            room, member = self._auth(code)
            if not member:
                return self._error(401, "身份已失效，请重新加入房间")

            if action == "answer":
                result, err = STORE.answer(code, member, str(body.get("wordId") or ""), bool(body.get("known")))
            elif action == "note":
                result, err = STORE.send_note(code, member, str(body.get("wordId") or ""))
                if not err:
                    result = {"note": result}
            elif action == "goal":
                result, err = None, None
                STORE.set_goal(code, member, self._valid_goal(body.get("dailyGoal")))
                result = {"dailyGoal": member["dailyGoal"]}
            elif action == "cheer":
                result, err = {"event": STORE.cheer(code, member, body.get("message"))}, None
            elif action == "review":
                result, err = STORE.review_word(code, member, str(body.get("wordId") or ""), bool(body.get("remembered")))
            elif action == "focus/start":
                result, err = STORE.focus_start(code, member, self._valid_duration(body.get("duration")))
            elif action == "focus/finish":
                result, err = STORE.focus_finish(code, member)
            elif action == "focus/cancel":
                result, err = {"cancelled": STORE.focus_cancel(code, member)}, None
            elif action == "focus/together-start":
                result, err = STORE.together_start(code, member, self._valid_duration(body.get("duration")))
            elif action == "focus/together-join":
                result, err = STORE.together_join(code, member)
            elif action == "focus/together-finish":
                result, err = STORE.together_finish(code, member)
            elif action == "focus/together-cancel":
                result, err = {"cancelled": STORE.together_cancel(code, member)}, None
            elif action == "quiz/submit":
                result, err = STORE.submit_quiz(code, member, str(body.get("quizId") or ""), body.get("answers"))
            elif action == "quiz/challenge":
                result, err = STORE.challenge_quiz(code, member)
            else:
                return self._error(404, "接口不存在")

            if err:
                return self._error(400, err)
            return self._json(200, result)
        return self._error(404, "接口不存在")

    @staticmethod
    def _valid_goal(value):
        try:
            goal = int(value)
        except (TypeError, ValueError):
            goal = 20
        return max(1, min(200, goal))

    @staticmethod
    def _valid_duration(value):
        try:
            minutes = int(value)
        except (TypeError, ValueError):
            minutes = 25
        return max(1, min(180, minutes))

    # ---------- SSE ----------

    def _sse(self, code, query):
        room, member = self._auth(code, query)
        if not member:
            return self._error(401, "身份已失效，请重新加入房间")
        q = STORE.subscribe(code, member["id"])
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            online = sorted({mid for (c, mid), qs in STORE.subscribers.items() if c == code and qs})
            hello = json.dumps({"state": STORE.snapshot(code, member["id"]), "online": online}, ensure_ascii=False)
            self.wfile.write(f"event: hello\ndata: {hello}\n\n".encode("utf-8"))
            self.wfile.flush()
            while True:
                try:
                    payload = q.get(timeout=20)
                    self.wfile.write(f"event: state\ndata: {payload}\n\n".encode("utf-8"))
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            STORE.unsubscribe(code, member["id"], q)

    # ---------- 静态文件 ----------

    def _static(self, path):
        if path in ("/", ""):
            path = "/index.html"
        rel = path.lstrip("/")
        full = os.path.normpath(os.path.join(WEB_DIR, rel))
        if not full.startswith(WEB_DIR + os.sep) and full != WEB_DIR:
            return self._error(403, "禁止访问")
        if not os.path.isfile(full):
            return self._error(404, "页面不存在")
        ext = os.path.splitext(full)[1].lower()
        ctype = "application/manifest+json" if rel == "manifest.json" else MIME_TYPES.get(ext, "application/octet-stream")
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)


def local_ips():
    """列出本机所有可用的局域网 IPv4 地址（排除回环与链路本地地址）。"""
    found = []
    seen = set()

    # 1) 通过 UDP connect 取得默认出口网卡的 IP（不实际发包）
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
            found.append(ip)
            seen.add(ip)
    except OSError:
        pass

    # 2) 枚举主机名解析出的所有 IPv4（覆盖多网卡场景）
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in seen and not ip.startswith("127.") and not ip.startswith("169.254."):
                found.append(ip)
                seen.add(ip)
    except OSError:
        pass

    return found


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.daemon_threads = True
    print(f"\n  💌 单词小情书 已启动！", flush=True)
    print(f"  ① 电脑本机：http://localhost:{port}", flush=True)
    ips = local_ips()
    if ips:
        print(f"  ② 同一 Wi-Fi 手机（任选其一）：", flush=True)
        for ip in ips:
            print(f"     http://{ip}:{port}", flush=True)
    else:
        print(f"  ② 未自动检测到局域网 IP，请用 ipconfig 查看后访问 http://<电脑IP>:{port}", flush=True)
    print(f"  ③ 异地公网：双击「手机访问.bat」生成 https 链接发给 TA", flush=True)
    print(f"  按 Ctrl+C 停止服务\n", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(f"\n  已停止，数据已保存在 {DB_FILE}", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
