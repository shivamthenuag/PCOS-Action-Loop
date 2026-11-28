import json
import os
import urllib.request
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from database import get_connection

BARRIER_MAP: dict[str, dict[str, Any]] = {
    "extreme fatigue": {
        "label": "Extreme Fatigue",
        "title": "2-min Seated Breathing & Gentle Stretch",
        "duration_min": 2,
        "target_reps": 5,
        "message": "Low energy happens. A 2-minute seated reset keeps your loop alive without draining you.",
    },
    "pelvic pain": {
        "label": "Pelvic Pain",
        "title": "2-min Pelvic Floor Release & Warm Rest",
        "duration_min": 2,
        "target_reps": 4,
        "message": "Comfort comes first. Switching to gentle relief—zero penalty to your progress.",
    },
    "no time": {
        "label": "No Time",
        "title": "2-min Desk Mobility Reset",
        "duration_min": 2,
        "target_reps": 6,
        "message": "Busy day? Two mindful minutes still protect your daily consistency.",
    },
    "stress": {
        "label": "Stress",
        "title": "2-min Slow Exhale & Shoulder Drop",
        "duration_min": 2,
        "target_reps": 5,
        "message": "High stress takes a toll. Let's calm your nervous system with slow breathing.",
    },
    "no equipment": {
        "label": "No Equipment",
        "title": "3-min Bodyweight Wall Push & Calf Raises",
        "duration_min": 3,
        "target_reps": 8,
        "message": "No band nearby? Bodyweight micro-movement keeps the habit intact.",
    },
}

DEFAULT_ADAPTATION: dict[str, Any] = {
    "title": "2-min Light Stretch Routine",
    "duration_min": 2,
    "target_reps": 5,
    "message": "Adjusted to a gentle 2-minute step—small consistent steps beat skipping.",
}


def adapt_action_for_barrier(barrier: str) -> dict[str, Any]:
    """Return a barrier-aware smaller action without penalizing the user."""
    cleaned = barrier.strip()
    matched = BARRIER_MAP.get(cleaned.lower())
    if matched:
        return dict(matched)
    return {"label": cleaned or "Other", **DEFAULT_ADAPTATION}


def recommend_for_cycle(
    cycle_phase: str, fatigue: int, pain: int, mood: int
) -> dict[str, Any]:
    """Recommend PCOS-aware workout intensity from cycle phase and daily symptoms (1-5)."""
    phase = cycle_phase.strip().lower()

    if pain >= 4 or fatigue >= 4 or (phase == "menstrual" and (pain >= 3 or fatigue >= 3)):
        return {
            "mode": "recovery",
            "title": "3-min Pelvic Relief & Gentle Band Mobility",
            "target_reps": 6,
            "duration_min": 3,
            "intensity": "cycle_light",
            "reason": "High fatigue/pain detected—protecting recovery without breaking your consistency.",
        }

    if phase in ("follicular", "ovulatory") and fatigue <= 2 and pain <= 2:
        return {
            "mode": "strength_window",
            "title": "12-min Progressive Resistance Band Flow",
            "target_reps": 14,
            "duration_min": 12,
            "intensity": "cycle_boost",
            "reason": f"Your {phase} phase and low symptom load make today ideal for steady strength.",
        }

    return {
        "mode": "steady",
        "title": "8-min Controlled Tempo Band Routine",
        "target_reps": 10,
        "duration_min": 8,
        "intensity": "standard",
        "reason": f"Balanced pace tailored for your {phase or 'current'} phase and energy ({mood}/5 mood).",
    }


def analyze_band_form(
    reps: int,
    avg_force: float,
    duration: int,
    accuracy_pct: float,
    left_force: float | None = None,
    right_force: float | None = None,
) -> list[str]:
    """Turn raw smart-band metrics into actionable coaching cues."""
    cues: list[str] = []

    if reps > 0 and duration > 0:
        sec_per_rep = duration / reps
        if sec_per_rep < 2.0:
            cues.append(f"You're rushing reps ({sec_per_rep:.1f}s/rep) — slow the release to 3s for better control.")
        elif sec_per_rep > 5.5:
            cues.append(f"Very slow tempo ({sec_per_rep:.1f}s/rep) — a slightly lighter pull keeps flow smooth.")
        else:
            cues.append(f"Great controlled tempo ({sec_per_rep:.1f}s/rep).")

    if left_force is not None and right_force is not None and max(left_force, right_force) > 0:
        diff_pct = abs(left_force - right_force) / max(left_force, right_force) * 100
        if diff_pct >= 7.5:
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


def compute_forgiving_streak(actions_desc: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Streak that forgives: both standard AND barrier-adapted completed days count as wins!
    If today isn't completed yet, the streak doesn't break—it checks from yesterday backward.
    """
    if not actions_desc:
        return {"forgiving_streak_days": 0, "consistency_score": 0.0, "adapted_wins": 0}

    today_str = datetime.now().strftime("%Y-%m-%d")
    streak = 0
    for idx, row in enumerate(actions_desc):
        if idx == 0 and row["action_date"] == today_str and row["completed"] == 0:
            continue  # Today is still in progress; don't penalize!
        if row["completed"] == 1:
            streak += 1
        else:
            break

    total = len(actions_desc)
    completed = sum(1 for a in actions_desc if a["completed"] == 1)
    adapted_wins = sum(1 for a in actions_desc if a["completed"] == 1 and a["intensity"] == "adapted")
    consistency_score = round((completed / total) * 100, 1) if total else 0.0

    return {
        "forgiving_streak_days": streak,
        "consistency_score": consistency_score,
        "adapted_wins": adapted_wins,
    }


def evaluate_adaptive_progression(user_id: str) -> dict[str, Any]:
    """
    Learn from recent barriers and streaks:
    - 3+ fatigue/pain barriers in last 7 days -> lower baseline target for next week.
    - 5+ consecutive completed days -> gently raise baseline target.
    """
    cutoff = (datetime.now() - timedelta(days=7)).isoformat()
    with get_connection() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            return {"adjusted": False, "reason": "User not found"}

        recent_barriers = conn.execute(
            "SELECT barrier FROM barrier_logs WHERE user_id = ? AND created_at >= ?",
            (user_id, cutoff),
        ).fetchall()
        actions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM daily_actions WHERE user_id = ? ORDER BY action_date DESC",
                (user_id,),
            ).fetchall()
        ]

        fatigue_hits = sum(
            1
            for b in recent_barriers
            if b["barrier"].lower() in ("extreme fatigue", "pelvic pain")
        )
        streak_info = compute_forgiving_streak(actions)
        cur_reps = user["base_target_reps"]
        cur_dur = user["base_duration_min"]

        if fatigue_hits >= 3 and cur_reps > 6:
            new_reps = max(6, cur_reps - 3)
            new_dur = max(5, cur_dur - 3)
            conn.execute(
                "UPDATE users SET base_target_reps = ?, base_duration_min = ? WHERE id = ?",
                (new_reps, new_dur, user_id),
            )
            return {
                "adjusted": True,
                "direction": "down",
                "new_target_reps": new_reps,
                "new_duration_min": new_dur,
                "reason": f"Detected {fatigue_hits} high-fatigue/pain days this week. Lowered baseline to {new_reps} reps ({new_dur} min) to prevent burnout.",
            }

        if streak_info["forgiving_streak_days"] >= 5 and fatigue_hits == 0 and cur_reps < 18:
            new_reps = min(18, cur_reps + 2)
            new_dur = min(15, cur_dur + 2)
            conn.execute(
                "UPDATE users SET base_target_reps = ?, base_duration_min = ? WHERE id = ?",
                (new_reps, new_dur, user_id),
            )
            return {
                "adjusted": True,
                "direction": "up",
                "new_target_reps": new_reps,
                "new_duration_min": new_dur,
                "reason": f"{streak_info['forgiving_streak_days']}-day forgiving streak! Gently raised baseline to {new_reps} reps ({new_dur} min).",
            }

        return {
            "adjusted": False,
            "direction": "steady",
            "new_target_reps": cur_reps,
            "new_duration_min": cur_dur,
            "reason": f"Baseline steady at {cur_reps} reps ({cur_dur} min). {fatigue_hits} fatigue hit(s) in 7d; streak is {streak_info['forgiving_streak_days']}d.",
        }


def build_weekly_insights(user_id: str) -> dict[str, Any] | None:
    """Compute weekly force delta %, top barrier + weekday, and learned optimal reminder time."""
    with get_connection() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            return None

        sessions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM band_sessions WHERE user_id = ? ORDER BY created_at ASC",
                (user_id,),
            ).fetchall()
        ]
        barriers = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM barrier_logs WHERE user_id = ?", (user_id,)
            ).fetchall()
        ]
        actions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM daily_actions WHERE user_id = ? ORDER BY action_date DESC",
                (user_id,),
            ).fetchall()
        ]
        latest_cycle = conn.execute(
            "SELECT * FROM cycle_logs WHERE user_id = ? ORDER BY logged_at DESC LIMIT 1",
            (user_id,),
        ).fetchone()

    now = datetime.now()
    week_ago = now - timedelta(days=7)
    two_weeks_ago = now - timedelta(days=14)

    this_week_forces, last_week_forces = [], []
    for s in sessions:
        dt = datetime.fromisoformat(s["created_at"])
        if dt >= week_ago:
            this_week_forces.append(s["avg_force"])
        elif dt >= two_weeks_ago:
            last_week_forces.append(s["avg_force"])

    this_avg = sum(this_week_forces) / len(this_week_forces) if this_week_forces else 0.0
    last_avg = sum(last_week_forces) / len(last_week_forces) if last_week_forces else 0.0
    force_change_pct = (
        round(((this_avg - last_avg) / last_avg) * 100, 1) if last_avg > 0 else 0.0
    )

    # Top barrier and its most common weekday
    top_barrier = None
    top_weekday = None
    if barriers:
        b_counts = Counter(b["barrier"] for b in barriers)
        top_barrier = b_counts.most_common(1)[0][0]
        weekdays = [
            datetime.fromisoformat(b["created_at"]).strftime("%A")
            for b in barriers
            if b["barrier"] == top_barrier
        ]
        top_weekday = Counter(weekdays).most_common(1)[0][0] if weekdays else None

    # Learn usual workout hour from completed_at timestamps
    hours = [
        datetime.fromisoformat(a["completed_at"]).hour
        for a in actions
        if a.get("completed_at")
    ]
    preferred_hour = Counter(hours).most_common(1)[0][0] if hours else 19
    nudge_dt = now.replace(hour=preferred_hour, minute=0)
    recommended_time_str = nudge_dt.strftime("%I:%M %p").lstrip("0")

    streak_info = compute_forgiving_streak(actions)
    progression = evaluate_adaptive_progression(user_id)

    headline = (
        f"Force is {'up' if force_change_pct >= 0 else 'down'} {abs(force_change_pct)}% this week"
        if last_avg > 0
        else "Building your week-1 force baseline"
    )
    if top_barrier and top_weekday:
        headline += f"; '{top_barrier}' shows up most on {top_weekday}s."

    return {
        "user_id": user_id,
        "headline": headline,
        "force_change_pct": force_change_pct,
        "this_week_avg_force": round(this_avg, 1),
        "last_week_avg_force": round(last_avg, 1),
        "top_barrier": top_barrier,
        "top_barrier_weekday": top_weekday,
        "forgiving_streak": streak_info,
        "adaptive_baseline": progression,
        "learned_reminder": {
            "optimal_hour_24h": preferred_hour,
            "optimal_time_label": recommended_time_str,
            "reason": f"Learned from {len(hours)} completed session(s) — you usually finish around {recommended_time_str}.",
        },
        "latest_cycle": dict(latest_cycle) if latest_cycle else None,
        "session_force_series": [
            {"date": s["created_at"][:10], "avg_force": s["avg_force"], "reps": s["reps"]}
            for s in sessions[-7:]
        ],
    }


def generate_coach_message(summary: dict[str, Any], insights: dict[str, Any]) -> dict[str, str]:
    """Generate empathetic daily nudge via Gemini LLM if configured, else smart rule-based fallback."""
    user = summary["user"]
    streak = insights["forgiving_streak"]
    cycle = insights.get("latest_cycle")
    force_pct = insights["force_change_pct"]

    prompt = (
        f"You are an empathetic PCOS movement coach. Write a warm 2-sentence daily nudge for {user['name']}. "
        f"Consistency score: {streak['consistency_score']}%, forgiving streak: {streak['forgiving_streak_days']} days "
        f"({streak['adapted_wins']} adapted days counted as wins), weekly force change: {force_pct:+.1f}%, "
        f"latest cycle phase: {cycle['cycle_phase'] if cycle else 'unknown'}. Never blame or give medical advice."
    )

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
            body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                return {"source": "llm_gemini", "message": text}
        except Exception:
            pass

    # Reliable rule-based fallback so live demo never breaks
    parts = [
        f"Hi {user['name']}, you're at {streak['consistency_score']}% consistency with a {streak['forgiving_streak_days']}-day forgiving streak ({streak['adapted_wins']} adapted days saved!)."
    ]
    if force_pct > 0:
        parts.append(f"Your band force is up {force_pct}% this week—keep your pace gentle and steady around {insights['learned_reminder']['optimal_time_label']}.")
    elif cycle:
        parts.append(f"Listening to your {cycle['cycle_phase']} phase today keeps the loop sustainable without burnout.")
    else:
        parts.append("Remember: even a 2-minute stretch keeps your habit loop alive.")

    return {"source": "rule_fallback", "message": " ".join(parts)}


def build_user_summary(user_id: str) -> dict[str, Any] | None:
    """Aggregate adherence, forgiving streak, band accuracy, cycle logs, and barrier trends."""
    with get_connection() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            return None

        actions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM daily_actions WHERE user_id = ? ORDER BY action_date DESC",
                (user_id,),
            ).fetchall()
        ]
        sessions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM band_sessions WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        ]
        barriers = [
            dict(r)
            for r in conn.execute(
                "SELECT barrier, adapted_action, created_at FROM barrier_logs WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        ]
        cycles = [
            dict(r)
            for r in conn.execute(
                "SELECT cycle_phase, fatigue, pain, mood, notes, logged_at FROM cycle_logs WHERE user_id = ? ORDER BY logged_at DESC",
                (user_id,),
            ).fetchall()
        ]

    total_actions = len(actions)
    completed_actions = sum(1 for a in actions if a["completed"] == 1)
    verified_actions = sum(1 for a in actions if a["verified_by_band"] == 1)
    adherence_pct = round((completed_actions / total_actions) * 100, 1) if total_actions else 0.0
    streak_info = compute_forgiving_streak(actions)

    total_sessions = len(sessions)
    total_reps = sum(s["reps"] for s in sessions)
    avg_force = round(sum(s["avg_force"] for s in sessions) / total_sessions, 1) if total_sessions else 0.0
    avg_accuracy = round(sum(s["accuracy_pct"] for s in sessions) / total_sessions, 1) if total_sessions else 0.0

    last_form_cues = (
        analyze_band_form(
            sessions[0]["reps"],
            sessions[0]["avg_force"],
            sessions[0]["duration"],
            sessions[0]["accuracy_pct"],
            sessions[0].get("left_force"),
            sessions[0].get("right_force"),
        )
        if sessions
        else []
    )

    return {
        "user": dict(user),
        "adherence": {
            "total_actions": total_actions,
            "completed_actions": completed_actions,
            "verified_by_band": verified_actions,
            "adherence_rate_pct": adherence_pct,
            **streak_info,
        },
        "band_metrics": {
            "total_sessions": total_sessions,
            "total_reps": total_reps,
            "avg_force_n": avg_force,
            "rep_accuracy_pct": avg_accuracy,
            "latest_form_cues": last_form_cues,
        },
        "barrier_trends": {
            "counts": dict(Counter(b["barrier"] for b in barriers)),
            "recent": barriers[:5],
        },
        "cycle_logs": cycles[:5],
        "recent_actions": actions[:7],
    }