import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "pcos_actionloop.db"
PERSONAS_PATH = Path(__file__).parent / "datasets" / "demo_personas.json"


def get_connection() -> sqlite3.Connection:
    """Return a SQLite connection with dict-like row access."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    """Safely add a column if upgrading an existing SQLite file."""
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db() -> None:
    """Create tables, migrate columns if needed, and seed personas from datasets/demo_personas.json."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                goal TEXT NOT NULL,
                consent_given INTEGER NOT NULL DEFAULT 0,
                base_target_reps INTEGER NOT NULL DEFAULT 12,
                base_duration_min INTEGER NOT NULL DEFAULT 10,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS daily_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                action_date TEXT NOT NULL,
                title TEXT NOT NULL,
                target_reps INTEGER NOT NULL,
                duration_min INTEGER NOT NULL,
                intensity TEXT NOT NULL DEFAULT 'standard',
                barrier TEXT,
                completed INTEGER NOT NULL DEFAULT 0,
                verified_by_band INTEGER NOT NULL DEFAULT 0,
                completed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS band_sessions (
                session_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                mode TEXT NOT NULL DEFAULT 'simulator',
                reps INTEGER NOT NULL,
                avg_force REAL NOT NULL,
                left_force REAL,
                right_force REAL,
                duration INTEGER NOT NULL,
                accuracy_pct REAL NOT NULL DEFAULT 95.0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS barrier_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                barrier TEXT NOT NULL,
                adapted_action TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cycle_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                cycle_phase TEXT NOT NULL,
                fatigue INTEGER NOT NULL,
                pain INTEGER NOT NULL,
                mood INTEGER NOT NULL,
                notes TEXT,
                logged_at TEXT NOT NULL
            );
            """
        )

        _ensure_column(conn, "users", "base_target_reps", "INTEGER NOT NULL DEFAULT 12")
        _ensure_column(conn, "users", "base_duration_min", "INTEGER NOT NULL DEFAULT 10")
        _ensure_column(conn, "daily_actions", "completed_at", "TEXT")
        _ensure_column(conn, "band_sessions", "left_force", "REAL")
        _ensure_column(conn, "band_sessions", "right_force", "REAL")

        # Seed all 3 judge-ready personas from JSON dataset if not yet loaded
        has_all_personas = conn.execute(
            "SELECT id FROM users WHERE id = ?", ("fatigue-user",)
        ).fetchone()

        if not has_all_personas and PERSONAS_PATH.exists():
            data = json.loads(PERSONAS_PATH.read_text(encoding="utf-8"))
            now = datetime.now()

            for p in data.get("personas", []):
                uid = p["id"]
                for table in ("cycle_logs", "barrier_logs", "band_sessions", "daily_actions"):
                    conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (uid,))
                conn.execute("DELETE FROM users WHERE id = ?", (uid,))

                conn.execute(
                    """
                    INSERT INTO users (id, name, goal, consent_given, base_target_reps, base_duration_min, created_at)
                    VALUES (?, ?, ?, 1, ?, ?, ?)
                    """,
                    (
                        uid,
                        p["name"],
                        p["goal"],
                        p["base_target_reps"],
                        p["base_duration_min"],
                        (now - timedelta(days=10)).isoformat(),
                    ),
                )

                for act in p.get("actions", []):
                    dt = now - timedelta(days=act["days_ago"])
                    comp_at = (
                        dt.replace(hour=act["hour"], minute=15).isoformat()
                        if act["completed"] and act["hour"] is not None
                        else None
                    )
                    conn.execute(
                        """
                        INSERT INTO daily_actions
                        (user_id, action_date, title, target_reps, duration_min, intensity, barrier, completed, verified_by_band, completed_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            uid,
                            dt.strftime("%Y-%m-%d"),
                            act["title"],
                            act["target_reps"],
                            act["duration_min"],
                            act["intensity"],
                            act["barrier"],
                            act["completed"],
                            act["verified_by_band"],
                            comp_at,
                        ),
                    )

                for sess in p.get("sessions", []):
                    dt = now - timedelta(days=sess["days_ago"])
                    conn.execute(
                        """
                        INSERT INTO band_sessions
                        (session_id, user_id, mode, reps, avg_force, left_force, right_force, duration, accuracy_pct, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            sess["session_id"],
                            uid,
                            sess["mode"],
                            sess["reps"],
                            sess["avg_force"],
                            sess.get("left_force"),
                            sess.get("right_force"),
                            sess["duration"],
                            sess["accuracy_pct"],
                            dt.isoformat(),
                        ),
                    )

                for bar in p.get("barriers", []):
                    dt = now - timedelta(days=bar["days_ago"])
                    conn.execute(
                        "INSERT INTO barrier_logs (user_id, barrier, adapted_action, created_at) VALUES (?, ?, ?, ?)",
                        (uid, bar["barrier"], bar["adapted_action"], dt.isoformat()),
                    )

                for cyc in p.get("cycles", []):
                    dt = now - timedelta(days=cyc["days_ago"])
                    conn.execute(
                        """
                        INSERT INTO cycle_logs (user_id, cycle_phase, fatigue, pain, mood, notes, logged_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (uid, cyc["cycle_phase"], cyc["fatigue"], cyc["pain"], cyc["mood"], cyc.get("notes"), dt.isoformat()),
                    )


def delete_user_data(user_id: str) -> None:
    """Erase all stored records for a user (Delete-My-Data safety control)."""
    with get_connection() as conn:
        for table in ("cycle_logs", "barrier_logs", "band_sessions", "daily_actions"):
            conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))