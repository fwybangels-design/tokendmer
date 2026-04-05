import sqlite3
from datetime import datetime

DB_PATH = "dm_tool.db"


def init():
    with sqlite3.connect(DB_PATH) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                message   TEXT NOT NULL
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS dm_history (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp    TEXT NOT NULL,
                user_id      TEXT NOT NULL,
                username     TEXT NOT NULL,
                message      TEXT NOT NULL,
                status       TEXT NOT NULL
            )
        """)
        con.commit()


def log(message: str):
    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            "INSERT INTO logs (timestamp, message) VALUES (?, ?)",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), message),
        )
        con.commit()


def log_dm(user_id: str, username: str, message: str, status: str):
    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            "INSERT INTO dm_history (timestamp, user_id, username, message, status) VALUES (?, ?, ?, ?, ?)",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), user_id, username, message, status),
        )
        con.commit()


def get_logs(limit: int = 200) -> list:
    with sqlite3.connect(DB_PATH) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT * FROM logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_dm_history(limit: int = 200) -> list:
    with sqlite3.connect(DB_PATH) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT * FROM dm_history ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
