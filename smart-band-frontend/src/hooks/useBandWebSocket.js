import { useCallback, useEffect, useRef, useState } from 'react';

const DEFAULT_WS_URL =
    import.meta.env.VITE_WS_URL ||
    `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}/ws/live/demo-user?mode=live_band`;

const MAX_HISTORY_POINTS = 140;

export const WS_DATA_CONTRACT = {
  schemaVersion: '1.2.0',
  transport: 'WebSocket (JSON @ 25Hz)',
  endpoint: '/ws/telemetry',
  fields: [
    { key: 'device_id', type: 'string', desc: 'ESP32 MAC / band identifier' },
    { key: 'source', type: '"hardware_band" | "mock_simulator"', desc: 'Telemetry origin flag' },
    { key: 'timestamp_ms', type: 'number', desc: 'Epoch ms from ESP32/server' },
    { key: 'force_n', type: 'number', desc: 'HX711 load-cell tension in Newtons' },
    { key: 'rep_count', type: 'number', desc: 'Detected valid repetition count' },
    { key: 'phase', type: '"REST" | "CONCENTRIC" | "HOLD" | "ECCENTRIC"', desc: 'Current movement phase' },
    { key: 'form_score', type: 'number', desc: 'Real-time cadence & stability (0-100)' },
    { key: 'coaching_cue', type: 'string', desc: 'Live UI feedback message' },
  ],
};

function buildCueForPhase(phase, formScore, isAdapted) {
  if (isAdapted) {
    if (phase === 'REST') return 'Breathe deeply — gentle pelvic release';
    if (phase === 'HOLD') return 'Soft hold — zero pain, zero strain';
    return 'Smooth low-intensity stretch cadence';
  }
  if (formScore < 76) return 'Slow eccentric return — stabilize core';
  if (phase === 'CONCENTRIC') return 'Steady pull — engage pelvic floor';
  if (phase === 'HOLD') return 'Peak tension locked — hold 1.5s';
  if (phase === 'ECCENTRIC') return 'Controlled release — great form!';
  return 'Ready for next rep — exhale on pull';
}

/**
 * Unified WebSocket + Mock Simulator telemetry hook.
 */
export function useBandWebSocket({ isAdaptedRoutine = false, targetReps = 12 } = {}) {
  const [mode, setMode] = useState('simulator');
  const [wsStatus, setWsStatus] = useState('simulated');
  const [isStreaming, setIsStreaming] = useState(true);
  const [resistancePreset, setResistancePreset] = useState('medium');
  const [simulateFormDip, setSimulateFormDip] = useState(false);

  const [telemetry, setTelemetry] = useState({
    device_id: 'ESP32-BAND-SIM-01',
    source: 'mock_simulator',
    timestamp_ms: Date.now(),
    force_n: 4.2,
    target_min_n: 38,
    target_max_n: 58,
    rep_count: 4,
    target_reps: targetReps,
    rep_accuracy_pct: 94.2,
    phase: 'REST',
    form_score: 93,
    coaching_cue: 'Ready for next rep — exhale on pull',
    battery_pct: 89,
    sample_rate_hz: 25,
  });

  const [history, setHistory] = useState(() => {
    const now = Date.now();
    return Array.from({ length: 60 }, (_, idx) => ({
      t: now - (60 - idx) * 40,
      force: 4 + Math.sin(idx * 0.25) * 1.2,
      phase: 'REST',
    }));
  });

  const wsRef = useRef(null);
  const simTickRef = useRef(0);
  const repCountRef = useRef(4);
  const lastPhaseRef = useRef('REST');

  const getTargetBand = useCallback(() => {
    if (isAdaptedRoutine) return { min: 8, max: 18, peak: 14 };
    if (resistancePreset === 'light') return { min: 22, max: 38, peak: 31 };
    if (resistancePreset === 'heavy') return { min: 52, max: 78, peak: 66 };
    return { min: 38, max: 58, peak: 49 };
  }, [isAdaptedRoutine, resistancePreset]);

  const appendTelemetry = useCallback((packet) => {
    setTelemetry(packet);
    setHistory((prev) => {
      const next = [
        ...prev,
        {
          t: packet.timestamp_ms,
          force: packet.force_n,
          phase: packet.phase,
        },
      ];
      return next.length > MAX_HISTORY_POINTS
        ? next.slice(next.length - MAX_HISTORY_POINTS)
        : next;
    });
  }, []);

  useEffect(() => {
    if (mode !== 'live') {
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
      setWsStatus('simulated');
      return;
    }

    setWsStatus('connecting');
    let socket;
    try {
      socket = new WebSocket(DEFAULT_WS_URL);
      wsRef.current = socket;

      socket.onopen = () => setWsStatus('connected');

      socket.onmessage = (event) => {
        if (!isStreaming) return;
        try {
          const parsed = JSON.parse(event.data);
          const band = getTargetBand();
          appendTelemetry({
            device_id: parsed.device_id || 'ESP32-BAND-HW-01',
            source: 'hardware_band',
            timestamp_ms: parsed.timestamp_ms || Date.now(),
            force_n: Number(parsed.force_n ?? 0),
            target_min_n: parsed.target_min_n ?? band.min,
            target_max_n: parsed.target_max_n ?? band.max,
            rep_count: Number(parsed.rep_count ?? repCountRef.current),
            target_reps: parsed.target_reps ?? targetReps,
            rep_accuracy_pct: Number(parsed.rep_accuracy_pct ?? 95.0),
            phase: parsed.phase || 'REST',
            form_score: Number(parsed.form_score ?? 92),
            coaching_cue: parsed.coaching_cue || 'Live hardware stream active',
            battery_pct: Number(parsed.battery_pct ?? 91),
            sample_rate_hz: Number(parsed.sample_rate_hz ?? 25),
          });
        } catch {
          // Ignore malformed packet
        }
      };

      socket.onerror = () => setWsStatus('disconnected');
      socket.onclose = () => {
        setWsStatus((prev) => (prev === 'simulated' ? 'simulated' : 'disconnected'));
      };
    } catch {
      setWsStatus('disconnected');
    }

    return () => {
      if (socket) socket.close();
    };
  }, [mode, isStreaming, appendTelemetry, getTargetBand, targetReps]);

  useEffect(() => {
    if (mode !== 'simulator' || !isStreaming) return;

    const intervalMs = 40;
    const timer = setInterval(() => {
      simTickRef.current += 1;
      const cycleLen = isAdaptedRoutine ? 95 : 85;
      const pos = (simTickRef.current % cycleLen) / cycleLen;
      const band = getTargetBand();

      let phase = 'REST';
      let normalized = 0.06;

      if (pos < 0.22) {
        phase = 'REST';
        normalized = 0.06 + Math.sin(pos * 25) * 0.015;
      } else if (pos < 0.48) {
        phase = 'CONCENTRIC';
        const p = (pos - 0.22) / 0.26;
        normalized = 0.06 + (1 - Math.cos(p * Math.PI)) * 0.47;
      } else if (pos < 0.66) {
        phase = 'HOLD';
        normalized = 0.96 + Math.sin(simTickRef.current * 0.45) * 0.03;
      } else {
        phase = 'ECCENTRIC';
        const p = (pos - 0.66) / 0.34;
        const speedCurve = simulateFormDip ? Math.pow(p, 0.45) : (1 - Math.cos(p * Math.PI)) / 2;
        normalized = 0.96 - speedCurve * 0.9;
      }

      if (lastPhaseRef.current === 'ECCENTRIC' && phase === 'REST') {
        repCountRef.current = repCountRef.current >= targetReps ? 1 : repCountRef.current + 1;
      }
      lastPhaseRef.current = phase;

      const jitter = (Math.random() - 0.5) * (simulateFormDip ? 4.2 : 1.1);
      const force = Math.max(1.5, Number((normalized * band.peak + jitter).toFixed(1)));
      const formScore = simulateFormDip
        ? Math.max(62, Math.round(71 + Math.sin(simTickRef.current * 0.2) * 6))
        : Math.min(99, Math.round(93 + Math.sin(simTickRef.current * 0.15) * 4));

      appendTelemetry({
        device_id: 'ESP32-BAND-SIM-01',
        source: 'mock_simulator',
        timestamp_ms: Date.now(),
        force_n: force,
        target_min_n: band.min,
        target_max_n: band.max,
        rep_count: repCountRef.current,
        target_reps: targetReps,
        rep_accuracy_pct: simulateFormDip ? 84.6 : 94.2,
        phase,
        form_score: formScore,
        coaching_cue: buildCueForPhase(phase, formScore, isAdaptedRoutine),
        battery_pct: 89,
        sample_rate_hz: 25,
      });
    }, intervalMs);

    return () => clearInterval(timer);
  }, [mode, isStreaming, isAdaptedRoutine, simulateFormDip, getTargetBand, targetReps, appendTelemetry]);

  const triggerManualRep = useCallback(() => {
    repCountRef.current = repCountRef.current >= targetReps ? 1 : repCountRef.current + 1;
    simTickRef.current = 24;
  }, [targetReps]);

  const resetSession = useCallback(() => {
    repCountRef.current = 0;
    simTickRef.current = 0;
    setTelemetry((prev) => ({
      ...prev,
      rep_count: 0,
      phase: 'REST',
      force_n: 3.5,
      coaching_cue: 'Session reset — ready when you are',
    }));
  }, []);

  return {
    mode,
    setMode,
    wsStatus,
    isStreaming,
    setIsStreaming,
    resistancePreset,
    setResistancePreset,
    simulateFormDip,
    setSimulateFormDip,
    telemetry,
    history,
    triggerManualRep,
    resetSession,
    wsUrl: DEFAULT_WS_URL,
  };
}
