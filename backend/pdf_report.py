import io
from datetime import datetime
from typing import Any

import qrcode
from fpdf import FPDF


def _safe_ascii(text: str) -> str:
    """Keep text Latin-1 safe for built-in Helvetica font in FPDF."""
    return str(text).encode("latin-1", "replace").decode("latin-1")


def _build_qr_buffer(url: str) -> io.BytesIO:
    """Generate a PNG QR code in memory."""
    qr = qrcode.QRCode(box_size=4, border=1)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f172a", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def generate_clinician_pdf(
    summary: dict[str, Any],
    insights: dict[str, Any],
    live_url: str = "http://127.0.0.1:8000/api/summary/demo-user",
) -> bytes:
    """Build a crisp 1-page clinician summary PDF with charts and QR code."""
    user = summary["user"]
    adherence = summary["adherence"]
    band = summary["band_metrics"]
    actions = summary["recent_actions"]
    cycle_logs = summary.get("cycle_logs", [])

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()
    pdf.set_margins(14, 10, 14)

    # --- Header Banner ---
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(0, 0, 210, 25, style="F")
    pdf.set_xy(14, 6)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(182, 7, "PCOS ActionLoop - Clinician Summary")
    pdf.ln(7)
    pdf.set_x(14)
    pdf.set_font("Helvetica", "", 8.5)
    generated_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    pdf.cell(
        182,
        5,
        _safe_ascii(
            f"Generated: {generated_str}  |  {insights['headline']}"
        ),
    )

    # --- Patient Box (Left) + QR Code (Right) ---
    pdf.set_text_color(15, 23, 42)
    pdf.set_fill_color(241, 245, 249)
    pdf.rect(14, 30, 152, 24, style="F")

    pdf.set_xy(18, 33)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(92, 6, _safe_ascii(f"Patient: {user['name']} ({user['id']})"))
    pdf.set_font("Helvetica", "", 9)
    consent_txt = "Consent: Yes" if user["consent_given"] else "Consent: Pending"
    pdf.cell(52, 6, consent_txt, align="R")

    pdf.set_xy(18, 40)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.cell(144, 5, _safe_ascii(f"Priority Goal: {user['goal'][:66]}"))
    pdf.set_xy(18, 46)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(
        144,
        5,
        _safe_ascii(
            f"Adaptive Target: {user.get('base_target_reps', 12)} reps / {user.get('base_duration_min', 10)} min  |  Optimal Nudge: {insights['learned_reminder']['optimal_time_label']}"
        ),
    )

    # QR Code linking to live JSON/dashboard
    qr_buf = _build_qr_buffer(live_url)
    pdf.set_draw_color(203, 213, 225)
    pdf.rect(170, 30, 26, 24, style="D")
    pdf.image(qr_buf, x=173, y=31, w=20, h=20)
    pdf.set_xy(170, 50.5)
    pdf.set_font("Helvetica", "B", 6.5)
    pdf.set_text_color(51, 65, 85)
    pdf.cell(26, 3.5, "Scan Live Data", align="C")

    # --- 4 Key Metric Cards ---
    y_cards = 59
    force_delta = insights["force_change_pct"]
    force_sign = "+" if force_delta >= 0 else ""
    top_b = insights.get("top_barrier") or "None"
    top_day = insights.get("top_barrier_weekday") or "No pattern"

    cards = [
        (
            "Consistency Score",
            f"{adherence['consistency_score']}%",
            f"{adherence['forgiving_streak_days']}d streak ({adherence['adapted_wins']} adapted)",
        ),
        (
            "Band Rep Accuracy",
            f"{band['rep_accuracy_pct']}%",
            f"{band['total_reps']} reps / {band['total_sessions']} sessions",
        ),
        (
            "Weekly Force Trend",
            f"{force_sign}{force_delta}%",
            f"{insights['this_week_avg_force']} N vs {insights['last_week_avg_force']} N",
        ),
        (
            "Top Barrier",
            _safe_ascii(top_b[:14]),
            _safe_ascii(f"Usual day: {top_day}"),
        ),
    ]
    card_w = 43.5
    gap = 2.66
    for idx, (label, value, sub) in enumerate(cards):
        x = 14 + idx * (card_w + gap)
        pdf.set_draw_color(203, 213, 225)
        pdf.set_fill_color(255, 255, 255)
        pdf.rect(x, y_cards, card_w, 24, style="DF")
        pdf.set_xy(x + 3, y_cards + 2.5)
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(card_w - 6, 4.5, label)
        pdf.set_xy(x + 3, y_cards + 8)
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(card_w - 6, 7, value)
        pdf.set_xy(x + 3, y_cards + 17)
        pdf.set_font("Helvetica", "", 7)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(card_w - 6, 4.5, sub)

    # --- Chart 1 (Left): Session Force Progression Bar Chart ---
    chart_y = 89
    pdf.set_draw_color(203, 213, 225)
    pdf.rect(14, chart_y, 88, 46, style="D")
    pdf.set_xy(17, chart_y + 2.5)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(82, 5, "Smart-Band Avg Force Trend (Newtons)")

    series = insights.get("session_force_series", [])
    if series:
        max_f = max(max(pt["avg_force"] for pt in series), 10.0)
        bar_area_x = 20
        bar_base_y = chart_y + 37
        max_bar_h = 25
        slot_w = 76 / max(len(series), 1)
        bar_w = min(10, slot_w * 0.65)
        for i, pt in enumerate(series):
            bx = bar_area_x + i * slot_w + (slot_w - bar_w) / 2
            bh = (pt["avg_force"] / max_f) * max_bar_h
            pdf.set_fill_color(37, 99, 235)  # Blue bar
            pdf.rect(bx, bar_base_y - bh, bar_w, bh, style="F")
            pdf.set_xy(bx - 2, bar_base_y - bh - 4)
            pdf.set_font("Helvetica", "", 6.5)
            pdf.set_text_color(30, 41, 59)
            pdf.cell(bar_w + 4, 3.5, f"{pt['avg_force']}", align="C")
            pdf.set_xy(bx - 2, bar_base_y + 1)
            pdf.set_text_color(100, 116, 139)
            pdf.cell(bar_w + 4, 3.5, pt["date"][5:], align="C")
    else:
        pdf.set_xy(18, chart_y + 20)
        pdf.set_font("Helvetica", "I", 8.5)
        pdf.cell(80, 5, "No band sessions recorded yet.")

    # --- Chart 2 (Right): Cycle Symptoms & Consistency Breakdown ---
    pdf.set_draw_color(203, 213, 225)
    pdf.rect(108, chart_y, 88, 46, style="D")
    pdf.set_xy(111, chart_y + 2.5)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(82, 5, "Cycle Context & Symptom Load (1-5)")

    if cycle_logs:
        latest = cycle_logs[0]
        pdf.set_xy(111, chart_y + 9)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(51, 65, 85)
        pdf.cell(
            82,
            5,
            _safe_ascii(f"Latest Phase: {latest['cycle_phase'].title()} ({latest['logged_at'][:10]})"),
        )
        metrics = [
            ("Fatigue", latest["fatigue"], (234, 88, 12)),
            ("Pain", latest["pain"], (220, 38, 38)),
            ("Mood", latest["mood"], (22, 163, 74)),
        ]
        for m_idx, (m_name, val, rgb) in enumerate(metrics):
            my = chart_y + 16 + m_idx * 8
            pdf.set_xy(111, my)
            pdf.set_font("Helvetica", "", 8)
            pdf.set_text_color(30, 41, 59)
            pdf.cell(18, 5, m_name)
            pdf.set_fill_color(226, 232, 240)
            pdf.rect(130, my + 0.8, 50, 3.8, style="F")
            pdf.set_fill_color(*rgb)
            pdf.rect(130, my + 0.8, (min(val, 5) / 5.0) * 50, 3.8, style="F")
            pdf.set_xy(182, my)
            pdf.cell(11, 5, f"{val}/5", align="R")
    else:
        pdf.set_xy(111, chart_y + 18)
        pdf.set_font("Helvetica", "I", 8.5)
        pdf.cell(82, 5, "No cycle/symptom logs recorded yet.")

    # --- Band Form Coaching Insights ---
    pdf.set_xy(14, 141)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(182, 6, "Smart-Band Form & Adaptive Coaching Notes")
    pdf.ln(6.5)

    cues = band.get("latest_form_cues") or ["Complete a band or simulator session for live form analysis."]
    cues_to_show = cues[:2] + [insights["adaptive_baseline"]["reason"]]
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(51, 65, 85)
    for cue in cues_to_show[:3]:
        pdf.set_x(16)
        pdf.cell(178, 5, _safe_ascii(f"- {cue[:105]}"))
        pdf.ln(5)

    # --- Recent Daily Action Table ---
    y_table = 169
    pdf.set_xy(14, y_table)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(182, 6, "Recent Daily Action Log (Adapted Days Count Toward Consistency)")
    pdf.ln(7)

    pdf.set_fill_color(226, 232, 240)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_x(14)
    pdf.cell(25, 6.5, "Date", border=1, fill=True)
    pdf.cell(83, 6.5, "Action Plan", border=1, fill=True)
    pdf.cell(34, 6.5, "Mode / Barrier", border=1, fill=True)
    pdf.cell(40, 6.5, "Status", border=1, fill=True)
    pdf.ln(6.5)

    pdf.set_font("Helvetica", "", 8)
    for row in actions[:7]:
        mode_txt = row["barrier"] if row["barrier"] else row["intensity"].title()
        if row["verified_by_band"]:
            status_txt = "Win (Band Verified)"
        elif row["completed"] and row["intensity"] == "adapted":
            status_txt = "Win (Adapted)"
        elif row["completed"]:
            status_txt = "Win (Self Check)"
        else:
            status_txt = "Pending"

        pdf.set_x(14)
        pdf.cell(25, 6.5, _safe_ascii(row["action_date"]), border=1)
        pdf.cell(83, 6.5, _safe_ascii(row["title"][:45]), border=1)
        pdf.cell(34, 6.5, _safe_ascii(str(mode_txt)[:19]), border=1)
        pdf.cell(40, 6.5, status_txt, border=1)
        pdf.ln(6.5)

    # --- Footer Disclaimer ---
    pdf.set_xy(14, 277)
    pdf.set_font("Helvetica", "I", 7.8)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(
        182,
        5,
        "Disclaimer: PCOS ActionLoop supports daily habit consistency and does not diagnose, treat, or cure PCOS.",
        align="C",
    )

    return bytes(pdf.output())