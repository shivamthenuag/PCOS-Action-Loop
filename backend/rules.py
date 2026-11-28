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