import json
import os
import urllib.request
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from database import get_connection

ROUTINES_PATH = Path(__file__).parent / "datasets" / "pcos_routines.json"
_ROUTINES = json.loads(ROUTINES_PATH.read_text(encoding="utf-8")) if ROUTINES_PATH.exists() else {}

BARRIER_MAP: dict[str, dict[str, Any]] = _ROUTINES.get("barrier_routines", {})
CYCLE_PLANS: dict[str, dict[str, Any]] = _ROUTINES.get("cycle_phase_plans", {})
BENCHMARKS: dict[str, Any] = _ROUTINES.get("band_benchmarks", {})

DEFAULT_ADAPTATION: dict[str, Any] = {
    "title": "2-min Light Stretch Routine",
    "duration_min": 2,
    "target_reps": 5,
    "message": "Adjusted to a gentle 2-minute step—small consistent steps beat skipping.",
}


def adapt_action_for_barrier(barrier: str) -> dict[str, Any]:
    """Return a barrier-aware smaller action from datasets/pcos_routines.json."""
    cleaned = barrier.strip()
    matched = BARRIER_MAP.get(cleaned.lower())
    if matched:
        return dict(matched)
    return {"label": cleaned or "Other", **DEFAULT_ADAPTATION}


def recommend_for_cycle(
    cycle_phase: str, fatigue: int, pain: int, mood: int
) -> dict[str, Any]:
    """Recommend PCOS-aware workout intensity using cycle dataset + symptom scores (1-5)."""
    phase = cycle_phase.strip().lower()

    if pain >= 4 or fatigue >= 4:
        plan = dict(CYCLE_PLANS.get("menstrual", {
            "recommended_mode": "recovery",
            "title": "3-min Pelvic Relief & Gentle Band Mobility",
            "target_reps": 6,
            "duration_min": 3,
            "intensity": "cycle_light",
        }))
        return {
            "mode": plan.get("recommended_mode", "recovery"),
            "title": plan["title"],
            "target_reps": plan["target_reps"],
            "duration_min": plan["duration_min"],
            "intensity": plan["intensity"],
            "reason": "High fatigue/pain detected—protecting recovery without breaking your consistency.",
        }

    plan = CYCLE_PLANS.get(phase, {
        "recommended_mode": "steady",
        "title": "8-min Controlled Tempo Band Routine",
        "target_reps": 10,
        "duration_min": 8,
        "intensity": "standard",
    })
    return {
        "mode": plan.get("recommended_mode", "steady"),
        "title": plan["title"],
        "target_reps": plan["target_reps"],
        "duration_min": plan["duration_min"],
        "intensity": plan["intensity"],
        "reason": f"Tailored from dataset for your {phase or 'current'} phase (mood {mood}/5).",
    }


def analyze_band_form(
    reps: int,
    avg_force: float,
    duration: int,
    accuracy_pct: float,
    left_force: float | None = None,
    right_force: float | None = None,
) -> list[str]:
    """Turn raw smart-band metrics into coaching cues using dataset benchmarks."""
    cues: list[str] = []
    min_sec, max_sec = BENCHMARKS.get("ideal_rep_seconds_range", [2.0, 5.5])
    asym_limit = BENCHMARKS.get("asymmetry_alert_percent", 7.5)

    if reps > 0 and duration > 0:
        sec_per_rep = duration / reps
        if sec_per_rep < min_sec:
            cues.append(f"You're rushing reps ({sec_per_rep:.1f}s/rep) — slow the release to 3s for better control.")
        elif sec_per_rep > max_sec:
            cues.append(f"Very slow tempo ({sec_per_rep:.1f}s/rep) — a slightly lighter pull keeps flow smooth.")
        else:
            cues.append(f"Great controlled tempo ({sec_per_rep:.1f}s/rep).")

    if left_force is not None and right_force is not None and max(left_force, right_force) > 0:
        diff_pct = abs(left_force - right_force) / max(left_force, right_force) * 100
        if diff_pct >= asym_limit:
            weaker = "Left" if left_force < right_force else "Right"
            cues.append(f"{weaker} side {diff_pct:.0f}% weaker — focus on an even pull.")
        else:
            cues.append("Balanced left/right force symmetry.")

    if accuracy_pct < 88:
        cues.append("Hold peak tension for 1s so the load cell locks every rep cleanly.")
    elif avg_force >= 15:
        cues.append(f"Strong resistance output ({avg_force:.1f} N avg).")
    elif avg_force > 0:
        cues.append(f"Steady light resistance ({avg_force:.1f} N avg).")

    return cues
    # ============================================================
# MISSING BACKEND FUNCTIONS
# ============================================================

def compute_forgiving_streak(actions: list[dict[str, Any]]) -> int:
    """Count completed action days, allowing one missed calendar day."""
    completed_dates = set()

    for action in actions:
        if action.get("completed"):
            try:
                completed_dates.add(
                    datetime.strptime(
                        action["action_date"], "%Y-%m-%d"
                    ).date()
                )
            except (ValueError, TypeError, KeyError):
                continue

    if not completed_dates:
        return 0

    today = datetime.now().date()

    # A streak can remain active if today or yesterday is completed.
    if today not in completed_dates and today - timedelta(days=1) not in completed_dates:
        return 0

    ordered = sorted(completed_dates, reverse=True)
    streak = 1
    previous = ordered[0]

    for current in ordered[1:]:
        gap = (previous - current).days

        if gap > 2:
            break

        streak += 1
        previous = current

    return streak


def evaluate_adaptive_progression(user_id: str) -> dict[str, Any]:
    """Evaluate recent band performance and suggest a cautious next target."""
    with get_connection() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()

        if not user:
            return {}

        sessions = conn.execute(
            """
            SELECT reps, avg_force, accuracy_pct, created_at
            FROM band_sessions
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 3
            """,
            (user_id,),
        ).fetchall()

    base_reps = int(user["base_target_reps"])
    base_duration = int(user["base_duration_min"])

    if not sessions:
        return {
            "status": "baseline",
            "recommended_reps": base_reps,
            "recommended_duration_min": base_duration,
            "reason": "Complete a band session to establish your performance baseline.",
        }

    avg_accuracy = sum(float(s["accuracy_pct"]) for s in sessions) / len(sessions)
    avg_reps = sum(int(s["reps"]) for s in sessions) / len(sessions)
    avg_force = sum(float(s["avg_force"]) for s in sessions) / len(sessions)

    if avg_accuracy >= 95 and avg_reps >= base_reps:
        recommended_reps = min(base_reps + 1, 20)
        status = "ready_for_small_progression"
        reason = "Recent sessions show consistent rep accuracy. A small target increase may be appropriate."
    elif avg_accuracy < 88:
        recommended_reps = base_reps
        status = "focus_on_form"
        reason = "Prioritize controlled movement and form before increasing the target."
    else:
        recommended_reps = base_reps
        status = "maintain"
        reason = "Maintain the current target while building consistency."

    return {
        "status": status,
        "recommended_reps": recommended_reps,
        "recommended_duration_min": base_duration,
        "recent_average_reps": round(avg_reps, 1),
        "recent_average_force": round(avg_force, 2),
        "recent_accuracy_pct": round(avg_accuracy, 1),
        "sessions_evaluated": len(sessions),
        "reason": reason,
    }


def build_user_summary(user_id: str) -> dict[str, Any] | None:
    """Build the user, adherence, band and recent-action summary."""
    with get_connection() as conn:
        user_row = conn.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()

        if not user_row:
            return None

        user = dict(user_row)

        all_actions = [
            dict(row)
            for row in conn.execute(
                """
                SELECT * FROM daily_actions
                WHERE user_id = ?
                ORDER BY action_date DESC, id DESC
                """,
                (user_id,),
            ).fetchall()
        ]

        sessions = [
            dict(row)
            for row in conn.execute(
                """
                SELECT * FROM band_sessions
                WHERE user_id = ?
                ORDER BY created_at DESC
                """,
                (user_id,),
            ).fetchall()
        ]

        cycle_logs = [
            dict(row)
            for row in conn.execute(
                """
                SELECT * FROM cycle_logs
                WHERE user_id = ?
                ORDER BY logged_at DESC
                """,
                (user_id,),
            ).fetchall()
        ]

    total_actions = len(all_actions)
    completed_actions = [
        action for action in all_actions if action["completed"]
    ]

    consistency = (
        round(len(completed_actions) / total_actions * 100)
        if total_actions else 0
    )

    adapted_wins = sum(
        1 for action in completed_actions
        if action["intensity"] == "adapted"
    )

    total_sessions = len(sessions)
    total_reps = sum(int(session["reps"]) for session in sessions)

    rep_accuracy = (
        round(
            sum(float(s["accuracy_pct"]) for s in sessions)
            / total_sessions,
            1,
        )
        if total_sessions else 0
    )

    latest_cues = []

    if sessions:
        latest = sessions[0]
        latest_cues = analyze_band_form(
            int(latest["reps"]),
            float(latest["avg_force"]),
            int(latest["duration"]),
            float(latest["accuracy_pct"]),
            latest["left_force"],
            latest["right_force"],
        )

    return {
        "user": user,
        "adherence": {
            "consistency_score": consistency,
            "forgiving_streak_days": compute_forgiving_streak(all_actions),
            "adapted_wins": adapted_wins,
            "completed_actions": len(completed_actions),
            "total_actions": total_actions,
        },
        "band_metrics": {
            "rep_accuracy_pct": rep_accuracy,
            "total_reps": total_reps,
            "total_sessions": total_sessions,
            "latest_form_cues": latest_cues,
        },
        "recent_actions": all_actions[:10],
        "cycle_logs": cycle_logs[:10],
    }


def build_weekly_insights(user_id: str) -> dict[str, Any] | None:
    """Build seven-day performance, barrier and reminder insights."""
    with get_connection() as conn:
        user = conn.execute(
            "SELECT id FROM users WHERE id = ?", (user_id,)
        ).fetchone()

        if not user:
            return None

        sessions = [
            dict(row)
            for row in conn.execute(
                """
                SELECT * FROM band_sessions
                WHERE user_id = ?
                ORDER BY created_at DESC
                """,
                (user_id,),
            ).fetchall()
        ]

        barriers = [
            dict(row)
            for row in conn.execute(
                """
                SELECT barrier, created_at
                FROM barrier_logs
                WHERE user_id = ?
                ORDER BY created_at DESC
                """,
                (user_id,),
            ).fetchall()
        ]

        completed_actions = [
            dict(row)
            for row in conn.execute(
                """
                SELECT completed_at
                FROM daily_actions
                WHERE user_id = ?
                  AND completed = 1
                  AND completed_at IS NOT NULL
                """,
                (user_id,),
            ).fetchall()
        ]

    now = datetime.now()
    this_week_start = now - timedelta(days=7)
    last_week_start = now - timedelta(days=14)

    def parse_date(value: str) -> datetime | None:
        try:
            return datetime.fromisoformat(value)
        except (ValueError, TypeError):
            return None

    this_week_sessions = []
    last_week_sessions = []

    for session in sessions:
        created = parse_date(session["created_at"])

        if not created:
            continue

        if created >= this_week_start:
            this_week_sessions.append(session)
        elif last_week_start <= created < this_week_start:
            last_week_sessions.append(session)

    this_week_force = (
        sum(float(s["avg_force"]) for s in this_week_sessions)
        / len(this_week_sessions)
        if this_week_sessions else 0.0
    )

    last_week_force = (
        sum(float(s["avg_force"]) for s in last_week_sessions)
        / len(last_week_sessions)
        if last_week_sessions else 0.0
    )

    if last_week_force > 0:
        force_change = round(
            ((this_week_force - last_week_force) / last_week_force) * 100,
            1,
        )
    else:
        force_change = 0.0

    recent_barriers = []

    for barrier in barriers:
        created = parse_date(barrier["created_at"])

        if created and created >= this_week_start:
            recent_barriers.append((barrier["barrier"], created))

    barrier_counts = Counter(b for b, _ in recent_barriers)

    if barrier_counts:
        top_barrier = barrier_counts.most_common(1)[0][0]

        matching_dates = [
            dt for name, dt in recent_barriers if name == top_barrier
        ]

        weekday_counts = Counter(
            dt.strftime("%A") for dt in matching_dates
        )
        top_barrier_weekday = weekday_counts.most_common(1)[0][0]
    else:
        top_barrier = None
        top_barrier_weekday = "No pattern"

    # Learn a reminder time from completed actions in the last 14 days.
    completion_hours = []

    for action in completed_actions:
        completed_at = parse_date(action["completed_at"])

        if completed_at and completed_at >= last_week_start:
            completion_hours.append(completed_at.hour)

    if completion_hours:
        common_hour = Counter(completion_hours).most_common(1)[0][0]
    else:
        common_hour = 19

    optimal_time_label = datetime.strptime(
        str(common_hour), "%H"
    ).strftime("%I:%M %p").lstrip("0")

    # Keep the chart series in chronological order.
    session_force_series = []

    for session in sorted(sessions, key=lambda s: s["created_at"]):
        created = parse_date(session["created_at"])

        if created and created >= this_week_start:
            session_force_series.append({
                "date": created.strftime("%Y-%m-%d"),
                "avg_force": round(float(session["avg_force"]), 2),
            })

    if not sessions:
        baseline_reason = "Complete a band session to establish your starting performance baseline."
    elif not this_week_sessions:
        baseline_reason = "No band sessions recorded this week. Resume at a comfortable level when ready."
    elif force_change > 0:
        baseline_reason = "Average measured force is higher than last week. Continue prioritizing controlled form."
    elif force_change < 0:
        baseline_reason = "Average measured force is lower than last week. Focus on comfort and consistent technique."
    else:
        baseline_reason = "Performance is being maintained. Build consistency before changing your target."

    if not sessions:
        headline = "Your movement baseline is ready to begin."
    elif this_week_sessions:
        headline = "Your weekly smart-band activity overview."
    else:
        headline = "Your weekly consistency overview."

    return {
        "headline": headline,
        "this_week_avg_force": round(this_week_force, 2),
        "last_week_avg_force": round(last_week_force, 2),
        "force_change_pct": force_change,
        "top_barrier": top_barrier,
        "top_barrier_weekday": top_barrier_weekday,
        "session_force_series": session_force_series,
        "adaptive_baseline": {
            "reason": baseline_reason,
        },
        "learned_reminder": {
            "optimal_time_label": optimal_time_label,
            "reason": "Estimated from your recent completed-action times."
            if completion_hours
            else "Default reminder time; more activity can help personalize it.",
        },
        "weekly_session_count": len(this_week_sessions),
        "weekly_barrier_count": len(recent_barriers),
    }


def generate_coach_message(
    summary: dict[str, Any],
    insights: dict[str, Any],
) -> dict[str, Any]:
    """Generate a supportive, rule-based coaching message."""
    user = summary["user"]
    adherence = summary["adherence"]
    band = summary["band_metrics"]

    streak = adherence["forgiving_streak_days"]
    adapted_wins = adherence["adapted_wins"]
    accuracy = band["rep_accuracy_pct"]

    if adapted_wins > 0:
        message = (
            f"Well done, {user['name']}! Your adapted actions count too. "
            "Choosing a gentler option on difficult days helps protect consistency."
        )
        focus = "Keep choosing comfortable, achievable actions."
    elif streak >= 3:
        message = (
            f"Great consistency, {user['name']}! "
            "You have built a positive activity routine. Keep progressing gradually."
        )
        focus = "Maintain your routine without rushing progression."
    elif accuracy and accuracy < 88:
        message = (
            f"Keep going, {user['name']}. Focus on controlled movement "
            "and comfortable form rather than increasing resistance."
        )
        focus = "Prioritize movement quality."
    else:
        message = (
            f"Every manageable step counts, {user['name']}. "
            "Start with a comfortable action and build consistency gradually."
        )
        focus = "Build a sustainable routine."

    return {
        "message": message,
        "focus": focus,
        "next_step": insights["adaptive_baseline"]["reason"],
        "reminder_time": insights["learned_reminder"]["optimal_time_label"],
        "disclaimer": "Habit-support guidance only; not a medical diagnosis or treatment.",
    }
