import asyncio
import json
import math
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

import database
import pdf_report
import rules


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    yield


app = FastAPI(
    title="PCOS ActionLoop API",
    description="Adaptive PCOS Habit Loop + Smart Resistance-Band Coach API",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Request Schemas ---
class OnboardRequest(BaseModel):
    user_id: str = Field(default="demo-user", min_length=1)
    name: str = Field(..., min_length=1)
    goal: str = Field(..., min_length=1)
    consent_given: bool = True


class CompleteActionRequest(BaseModel):
    user_id: str = "demo-user"
    action_id: int | None = None
    verified_by_band: bool = False


class AdaptActionRequest(BaseModel):
    user_id: str = "demo-user"
    barrier: str = Field(..., min_length=1)


class CycleLogRequest(BaseModel):
    user_id: str = "demo-user"
    cycle_phase: Literal["menstrual", "follicular", "ovulatory", "luteal", "irregular"] = "follicular"
    fatigue: int = Field(..., ge=1, le=5)
    pain: int = Field(..., ge=1, le=5)
    mood: int = Field(..., ge=1, le=5)
    notes: str | None = None


class BandSessionRequest(BaseModel):
    session_id: str = Field(default_factory=lambda: f"sess_{uuid.uuid4().hex[:8]}")
    user_id: str = "demo-user"
    mode: Literal["live_band", "simulator"] = "simulator"
    reps: int = Field(..., ge=0)
    avg_force: float = Field(..., ge=0)
    left_force: float | None = Field(default=None, ge=0)
    right_force: float | None = Field(default=None, ge=0)
    duration: int = Field(..., ge=0)
    accuracy_pct: float = Field(default=95.0, ge=0, le=100)


class ReminderTriggerRequest(BaseModel):
    user_id: str = "demo-user"
    channel: Literal["whatsapp", "telegram", "push"] = "whatsapp"


# --- WebSocket Connection Manager ---
class ConnectionManager:
    def __init__(self) -> None:
        self.dashboards: dict[str, list[WebSocket]] = {}

    async def connect(self, user_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self.dashboards.setdefault(user_id, []).append(ws)

    def disconnect(self, user_id: str, ws: WebSocket) -> None:
        conns = self.dashboards.get(user_id, [])
        if ws in conns:
            conns.remove(ws)

    async def broadcast(self, user_id: str, payload: dict) -> None:
        dead: list[WebSocket] = []
        for ws in self.dashboards.get(user_id, []):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(user_id, ws)


manager = ConnectionManager()


def _get_or_create_today_action(user_id: str) -> dict:
    today = datetime.now().strftime("%Y-%m-%d")
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM daily_actions WHERE user_id = ? AND action_date = ? ORDER BY id DESC LIMIT 1",
            (user_id, today),
        ).fetchone()
        if row:
            return dict(row)

        user = conn.execute("SELECT base_target_reps, base_duration_min FROM users WHERE id = ?", (user_id,)).fetchone()
        reps = user["base_target_reps"] if user else 12
        dur = user["base_duration_min"] if user else 10

        conn.execute(
            """
            INSERT INTO daily_actions (user_id, action_date, title, target_reps, duration_min, intensity)
            VALUES (?, ?, ?, ?, ?, 'standard')
            """,
            (user_id, today, f"{dur}-min Resistance Band Rows", reps, dur),
        )
        new_row = conn.execute(
            "SELECT * FROM daily_actions WHERE user_id = ? AND action_date = ? ORDER BY id DESC LIMIT 1",
            (user_id, today),
        ).fetchone()
        return dict(new_row)


# --- REST Endpoints ---
@app.get("/")
def health_check():
    return {
        "status": "ok",
        "service": "PCOS ActionLoop Backend v2",
        "docs_url": "/docs",
    }


@app.post("/api/onboard")
def onboard_user(payload: OnboardRequest):
    if not payload.consent_given:
        raise HTTPException(status_code=400, detail="User consent is required before saving data.")

    now = datetime.now().isoformat()
    with database.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (id, name, goal, consent_given, created_at)
            VALUES (?, ?, ?, 1, ?)
            ON CONFLICT(id) DO UPDATE SET name = excluded.name, goal = excluded.goal, consent_given = 1
            """,
            (payload.user_id, payload.name, payload.goal, now),
        )
    today_action = _get_or_create_today_action(payload.user_id)
    return {"message": "Onboarding saved", "user_id": payload.user_id, "today_action": today_action}


@app.get("/api/action/today")
def get_today_action(user_id: str = Query(default="demo-user")):
    with database.get_connection() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found. Call /api/onboard first.")
        actions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM daily_actions WHERE user_id = ? ORDER BY action_date DESC",
                (user_id,),
            ).fetchall()
        ]
    action = _get_or_create_today_action(user_id)
    streak = rules.compute_forgiving_streak(actions)
    return {"user": dict(user), "action": action, "forgiving_streak": streak}


@app.post("/api/action/complete")
def complete_action(payload: CompleteActionRequest):
    today_action = _get_or_create_today_action(payload.user_id)
    target_id = payload.action_id or today_action["id"]
    now = datetime.now().isoformat()
    with database.get_connection() as conn:
        conn.execute(
            """
            UPDATE daily_actions
            SET completed = 1, verified_by_band = ?, completed_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (1 if payload.verified_by_band else 0, now, target_id, payload.user_id),
        )
        updated = conn.execute("SELECT * FROM daily_actions WHERE id = ?", (target_id,)).fetchone()

    progression = rules.evaluate_adaptive_progression(payload.user_id)
    return {"message": "Action counted as a win!", "action": dict(updated), "adaptive_progression": progression}


@app.post("/api/action/adapt")
def adapt_action(payload: AdaptActionRequest):
    adapted = rules.adapt_action_for_barrier(payload.barrier)
    today_action = _get_or_create_today_action(payload.user_id)
    now = datetime.now().isoformat()

    with database.get_connection() as conn:
        conn.execute(
            """
            UPDATE daily_actions
            SET title = ?, target_reps = ?, duration_min = ?, intensity = 'adapted', barrier = ?
            WHERE id = ?
            """,
            (
                adapted["title"],
                adapted["target_reps"],
                adapted["duration_min"],
                adapted["label"],
                today_action["id"],
            ),
        )
        conn.execute(
            "INSERT INTO barrier_logs (user_id, barrier, adapted_action, created_at) VALUES (?, ?, ?, ?)",
            (payload.user_id, adapted["label"], adapted["title"], now),
        )
        updated = conn.execute("SELECT * FROM daily_actions WHERE id = ?", (today_action["id"],)).fetchone()

    progression = rules.evaluate_adaptive_progression(payload.user_id)
    return {
        "message": adapted["message"],
        "adapted": adapted,
        "action": dict(updated),
        "adaptive_progression": progression,
    }


@app.post("/api/cycle")
def log_cycle_and_plan(payload: CycleLogRequest):
    """Log PCOS cycle phase & symptoms (1-5) and adapt today's plan accordingly."""
    now = datetime.now().isoformat()
    rec = rules.recommend_for_cycle(payload.cycle_phase, payload.fatigue, payload.pain, payload.mood)
    today_action = _get_or_create_today_action(payload.user_id)

    with database.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO cycle_logs (user_id, cycle_phase, fatigue, pain, mood, notes, logged_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (payload.user_id, payload.cycle_phase, payload.fatigue, payload.pain, payload.mood, payload.notes, now),
        )
        conn.execute(
            """
            UPDATE daily_actions
            SET title = ?, target_reps = ?, duration_min = ?, intensity = ?
            WHERE id = ?
            """,
            (rec["title"], rec["target_reps"], rec["duration_min"], rec["intensity"], today_action["id"]),
        )
        updated = conn.execute("SELECT * FROM daily_actions WHERE id = ?", (today_action["id"],)).fetchone()

    return {
        "message": rec["reason"],
        "recommendation": rec,
        "updated_action": dict(updated),
    }


@app.post("/api/sessions")
async def save_band_session(payload: BandSessionRequest):
    now = datetime.now().isoformat()
    today_action = _get_or_create_today_action(payload.user_id)
    form_cues = rules.analyze_band_form(
        payload.reps,
        payload.avg_force,
        payload.duration,
        payload.accuracy_pct,
        payload.left_force,
        payload.right_force,
    )

    with database.get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO band_sessions
            (session_id, user_id, mode, reps, avg_force, left_force, right_force, duration, accuracy_pct, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.session_id,
                payload.user_id,
                payload.mode,
                payload.reps,
                payload.avg_force,
                payload.left_force,
                payload.right_force,
                payload.duration,
                payload.accuracy_pct,
                now,
            ),
        )
        conn.execute(
            "UPDATE daily_actions SET completed = 1, verified_by_band = 1, completed_at = ? WHERE id = ?",
            (now, today_action["id"]),
        )

    event = {
        "event": "session_completed",
        "session_id": payload.session_id,
        "mode": payload.mode,
        "reps": payload.reps,
        "avg_force": payload.avg_force,
        "duration": payload.duration,
        "form_cues": form_cues,
    }
    await manager.broadcast(payload.user_id, event)
    return {"message": "Session verified & saved", "session": event}


@app.get("/api/summary/{user_id}")
def get_summary(user_id: str):
    summary = rules.build_user_summary(user_id)
    if not summary:
        raise HTTPException(status_code=404, detail="User not found")
    return summary


@app.get("/api/insights/{user_id}")
def get_weekly_insights(user_id: str):
    insights = rules.build_weekly_insights(user_id)
    if not insights:
        raise HTTPException(status_code=404, detail="User not found")
    return insights


@app.get("/api/coach/{user_id}")
def get_ai_coach_message(user_id: str):
    summary = rules.build_user_summary(user_id)
    insights = rules.build_weekly_insights(user_id)
    if not summary or not insights:
        raise HTTPException(status_code=404, detail="User not found")
    coach = rules.generate_coach_message(summary, insights)
    return {"user_id": user_id, **coach}


@app.get("/api/reminders/{user_id}")
def get_adaptive_reminder(user_id: str):
    insights = rules.build_weekly_insights(user_id)
    if not insights:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "user_id": user_id,
        **insights["learned_reminder"],
        "channels_supported": ["whatsapp", "telegram", "push"],
    }


@app.post("/api/reminders/send")
def trigger_reminder_preview(payload: ReminderTriggerRequest):
    insights = rules.build_weekly_insights(payload.user_id)
    summary = rules.build_user_summary(payload.user_id)
    if not insights or not summary:
        raise HTTPException(status_code=404, detail="User not found")

    today_action = _get_or_create_today_action(payload.user_id)
    optimal = insights["learned_reminder"]["optimal_time_label"]
    msg = (
        f"Hey {summary['user']['name']}! It's {optimal} — ready for '{today_action['title']}'? "
        f"If energy is low, tap a barrier for a gentle 2-min swap (streak stays safe!)."
    )
    return {
        "status": "queued_for_demo",
        "channel": payload.channel,
        "scheduled_for": optimal,
        "message_preview": msg,
    }


@app.get("/api/hardware/bom")
def get_hardware_bom():
    """Sub-Rs 1,000 Smart Resistance-Band Coach BOM & sensor architecture."""
    items = [
        {"component": "ESP32 DevKit v1 (Wi-Fi + BLE)", "purpose": "Filtering, rep detection, WebSocket stream", "cost_inr": 380},
        {"component": "5kg Load Cell + HX711 Amplifier", "purpose": "Measures pulling force (Newtons)", "cost_inr": 240},
        {"component": "MPU6050 6-Axis IMU", "purpose": "Motion & tempo tracking", "cost_inr": 140},
        {"component": "Mini Coin Vibration Motor", "purpose": "Haptic cue on rep completion", "cost_inr": 45},
        {"component": "Resistance Band + Jumper Wires", "purpose": "Mechanical band + wiring", "cost_inr": 150},
    ]
    total = sum(i["cost_inr"] for i in items)
    return {
        "budget_limit_inr": 1000,
        "total_cost_inr": total,
        "under_budget": total < 1000,
        "data_contract": ["session_id", "reps", "avg_force", "duration"],
        "items": items,
    }


@app.get("/api/report/{user_id}/pdf")
def export_clinician_pdf(user_id: str, request: Request):
    summary = rules.build_user_summary(user_id)
    insights = rules.build_weekly_insights(user_id)
    if not summary or not insights:
        raise HTTPException(status_code=404, detail="User not found")

    base_url = str(request.base_url).rstrip("/")
    live_url = f"{base_url}/api/summary/{user_id}"
    pdf_bytes = pdf_report.generate_clinician_pdf(summary, insights, live_url=live_url)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="pcos_actionloop_{user_id}.pdf"'},
    )


@app.delete("/api/user/{user_id}")
def delete_my_data(user_id: str):
    database.delete_user_data(user_id)
    return {"message": f"All data for '{user_id}' has been permanently deleted."}


# --- WebSocket Endpoints (Live Band vs Mock Simulator) ---
@app.websocket("/ws/live/{user_id}")
async def websocket_live_dashboard(
    websocket: WebSocket,
    user_id: str,
    mode: str = Query(default="simulator"),
):
    await manager.connect(user_id, websocket)
    session_id = f"ws_{uuid.uuid4().hex[:8]}"
    tick = 0
    reps = 0
    forces: list[float] = []

    try:
        if mode == "simulator":
            while True:
                tick += 1
                phase = (tick % 10) / 10.0
                force_n = round(max(0.5, 24.0 * math.sin(phase * math.pi)), 2)
                left_f = round(force_n * 0.47, 2)
                right_f = round(force_n * 0.53, 2)
                forces.append(force_n)
                duration_s = max(1, int(tick * 0.35))

                if tick % 10 == 5:
                    feedback = "Hold peak tension 1s — good control!"
                elif tick % 10 == 0:
                    reps += 1
                    feedback = f"Rep {reps} verified! Smooth tempo."
                elif force_n > 10:
                    feedback = "Steady upward pull"
                else:
                    feedback = "Slow controlled release"

                cues = rules.analyze_band_form(
                    max(1, reps),
                    round(sum(forces) / len(forces), 2),
                    duration_s,
                    96.0,
                    left_f,
                    right_f,
                )

                await websocket.send_json(
                    {
                        "event": "telemetry",
                        "mode": "simulator",
                        "session_id": session_id,
                        "reps": reps,
                        "force_n": force_n,
                        "left_force": left_f,
                        "right_force": right_f,
                        "avg_force": round(sum(forces) / len(forces), 2),
                        "duration": duration_s,
                        "form_feedback": feedback,
                        "coaching_cues": cues,
                    }
                )

                try:
                    msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.35)
                    if msg.strip().lower() == "reset":
                        tick, reps = 0, 0
                        forces.clear()
                except asyncio.TimeoutError:
                    pass
        else:
            await websocket.send_json(
                {
                    "event": "status",
                    "mode": "live_band",
                    "message": "Listening for ESP32 smart band packets...",
                }
            )
            while True:
                await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(user_id, websocket)


@app.websocket("/ws/band/{user_id}")
async def websocket_esp32_input(websocket: WebSocket, user_id: str):
    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            data.setdefault("event", "telemetry")
            data["mode"] = "live_band"
            data["coaching_cues"] = rules.analyze_band_form(
                data.get("reps", 0),
                data.get("avg_force", 0.0),
                data.get("duration", 0),
                data.get("accuracy_pct", 95.0),
                data.get("left_force"),
                data.get("right_force"),
            )
            await manager.broadcast(user_id, data)
    except WebSocketDisconnect:
        pass