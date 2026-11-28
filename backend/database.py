import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "pcos_actionloop.db"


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
    """Create tables, migrate new columns if needed, and seed 14-day demo data."""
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

        # Safe migrations if pcos_actionloop.db already existed from Step 3
        _ensure_column(conn, "users", "base_target_reps", "INTEGER NOT NULL DEFAULT 12")
        _ensure_column(conn, "users", "base_duration_min", "INTEGER NOT NULL DEFAULT 10")
        _ensure_column(conn, "daily_actions", "completed_at", "TEXT")
        _ensure_column(conn, "band_sessions", "left_force", "REAL")
        _ensure_column(conn, "band_sessions", "right_force", "REAL")

        # Seed rich 10-day demo data if only 0-5 actions exist (first run or fresh DB)
        action_count = conn.execute(
            "SELECT COUNT(*) FROM daily_actions WHERE user_id = ?", ("demo-user",)
        ).fetchone()[0]

        if action_count <= 5:
            # Reset demo-user cleanly for rich 10-day weekly comparison demo
            for table in ("cycle_logs", "barrier_logs", "band_sessions", "daily_actions"):
                conn.execute(f"DELETE FROM {table} WHERE user_id = ?", ("demo-user",))
            conn.execute("DELETE FROM users WHERE id = ?", ("demo-user",))

            now = datetime.now()
            conn.execute(
                """
                INSERT INTO users (id, name, goal, consent_given, base_target_reps, base_duration_min, created_at)
                VALUES (?, ?, ?, 1, 12, 10, ?)
                """,
                ("demo-user", "Ananya", "Build steady strength 3x a week without burnout", (now - timedelta(days=10)).isoformat()),
            )

            # 10 days of actions (last week vs this week) completed mostly around 19:00
            seed_actions = [
                (9, "10-min Resistance Band Rows", 12, 10, "standard", None, 1, 1, 19),
                (8, "10-min Banded Squats & Pulls", 12, 10, "standard", None, 1, 1, 19),
                (7, "2-min Desk Mobility Reset", 6, 2, "adapted", "No Time", 1, 0, 20),
                (6, "10-min Resistance Band Rows", 12, 10, "standard", None, 0, 0, None),
                (5, "10-min Upper Body Band Pulls", 12, 10, "standard", None, 1, 1, 19),
                (4, "2-min Seated Breathing & Gentle Stretch", 5, 2, "adapted", "Extreme Fatigue", 1, 0, 18),
                (3, "10-min Banded Squats & Pulls", 12, 10, "standard", None, 1, 1, 19),
                (2, "2-min Desk Mobility Reset", 6, 2, "adapted", "No Time", 1, 0, 19),
                (1, "10-min Resistance Band Rows", 12, 10, "standard", None, 1, 1, 19),
                (0, "10-min Resistance Band Rows", 12, 10, "standard", None, 0, 0, None),
            ]
            for days_ago, title, reps, dur, intensity, barrier, comp, ver, hr in seed_actions:
                dt = now - timedelta(days=days_ago)
                comp_at = dt.replace(hour=hr, minute=15).isoformat() if comp and hr is not None else None
                conn.execute(
                    """
                    INSERT INTO daily_actions
                    (user_id, action_date, title, target_reps, duration_min, intensity, barrier, completed, verified_by_band, completed_at)
                    VALUES ('demo-user', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (dt.strftime("%Y-%m-%d"), title, reps, dur, intensity, barrier, comp, ver, comp_at),
                )

            # Sessions showing +8% force improvement this week vs last week
            seed_sessions = [
                ("sess_w1_01", "demo-user", "live_band", 12, 16.5, 15.8, 17.2, 42, 92.0, (now - timedelta(days=9)).isoformat()),
                ("sess_w1_02", "demo-user", "live_band", 12, 16.8, 16.0, 17.6, 40, 93.5, (now - timedelta(days=8)).isoformat()),
                ("sess_w2_01", "demo-user", "live_band", 12, 17.8, 17.1, 18.5, 38, 95.0, (now - timedelta(days=5)).isoformat()),
                ("sess_w2_02", "demo-user", "simulator", 12, 18.1, 17.6, 18.6, 36, 96.0, (now - timedelta(days=3)).isoformat()),
                ("sess_w2_03", "demo-user", "live_band", 13, 18.4, 17.8, 19.0, 39, 97.0, (now - timedelta(days=1)).isoformat()),
            ]
            conn.executemany(
                """
                INSERT INTO band_sessions
                (session_id, user_id, mode, reps, avg_force, left_force, right_force, duration, accuracy_pct, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                seed_sessions,
            )

            seed_barriers = [
                ("demo-user", "No Time", "2-min Desk Mobility Reset", (now - timedelta(days=7)).isoformat()),
                ("demo-user", "Extreme Fatigue", "2-min Seated Breathing & Gentle Stretch", (now - timedelta(days=4)).isoformat()),
                ("demo-user", "No Time", "2-min Desk Mobility Reset", (now - timedelta(days=2)).isoformat()),
            ]
            conn.executemany(
                "INSERT INTO barrier_logs (user_id, barrier, adapted_action, created_at) VALUES (?, ?, ?, ?)",
                seed_barriers,
            )

            seed_cycles = [
                ("demo-user", "menstrual", 4, 3, 2, "Lower back cramps, preferred light stretch", (now - timedelta(days=4)).isoformat()),
                ("demo-user", "follicular", 2, 1, 4, "Energy returning nicely", (now - timedelta(days=1)).isoformat()),
            ]
            conn.executemany(
                "INSERT INTO cycle_logs (user_id, cycle_phase, fatigue, pain, mood, notes, logged_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                seed_cycles,
            )


def delete_user_data(user_id: str) -> None:
    """Erase all stored records for a user (Delete-My-Data safety control)."""
    with get_connection() as conn:
        for table in ("cycle_logs", "barrier_logs", "band_sessions", "daily_actions"):
            conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))