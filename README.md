PelviPulse PCOS Support — Smart Band & Cycle Care
2. **Install dependencies:**
   bash
   npm install
   (On Windows PowerShell if script execution is restricted, use `npm.cmd install`.)
3. **Start the development server:**
    npm run dev
   *(Or `npm.cmd run dev` on Windows PowerShell.)*
4. Open **`http://localhost:5173/`** in your browser.
    Backend Integration Contract
    [vite.config.js](smart-band-frontend/vite.config.js) proxies `/ws` and `/api` requests to `http://localhost:8000`:
    **`WS /ws/telemetry`** — Streams 25 Hz JSON packets when **Hardware Band Connected** is selected:
    json
    {
    "device_id": "ESP32-BAND-HW-01",
    "source": "hardware_band",
    "timestamp_ms": 1795892678335,
    "force_n": 46.5,
    "rep_count": 5,
    "phase": "HOLD",
    "form_score": 94,
    "coaching_cue": "Peak tension locked — hold 1.5s",
    "battery_pct": 91
  }
**`POST /api/reports/clinician-pdf`** — Accepts summary telemetry JSON and returns a downloadable `application/pdf` 1-page clinician report.
## Hardware Bill of Materials (Sub-₹1,000)
| Component | Purpose | Cost (₹) 
| ESP32 Wi-Fi + BLE Microcontroller | Edge sampling (25 Hz) & WebSocket streaming | ₹260 
| 20kg / 50kg Strain Gauge Load Cell | Inline pull force measurement (N / kgf) | ₹145 
| HX711 24-Bit Precision ADC | Amplifies mV bridge output | ₹55 
| MPU6050 6-Axis IMU *(Optional)* | Pelvic tilt & eccentric cadence tracking | ₹95 
| 3.7V 600mAh LiPo + TP4056 USB-C | Rechargeable portable power | ₹155 
| Medical-Grade TPE Band + Anchor Clip | Consistent resistance & strain housing | ₹180 |
| Tactile Tare Button, LED & PLA Shell | Calibration & protective enclosure | ₹60 |
| Total (with IMU / without IMU) | | ₹950  ₹855** 
