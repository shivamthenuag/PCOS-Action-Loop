export const DAILY_FATIGUE_PLANS = {
  low: {
    id: 'low',
    label: 'Fresh / Low Fatigue',
    intensity: 'Moderate-High (38–58 N Band Load)',
    duration: '18 min',
    targetReps: 12,
    isAdapted: false,
    exercises: [
      { name: 'Banded Pelvic Floor Bridge', sets: '3 sets', reps: '12 reps (3s hold)', rest: '45s rest', intensity: 'Moderate (45 N)' },
      { name: 'Resisted Core Pallof Press', sets: '3 sets', reps: '10 reps / side', rest: '40s rest', intensity: 'Moderate (40 N)' },
      { name: 'Banded Clamshell External Rotation', sets: '2 sets', reps: '12 reps / side', rest: '30s rest', intensity: 'Light-Mod (32 N)' },
    ],
  },
  moderate: {
    id: 'moderate',
    label: 'Moderate Fatigue',
    intensity: 'Light-Moderate (18–32 N Band Load)',
    duration: '10 min',
    targetReps: 8,
    isAdapted: true,
    exercises: [
      { name: 'Supported Banded Glute Bridge', sets: '2 sets', reps: '8 slow reps', rest: '45s rest', intensity: 'Light (22 N)' },
      { name: 'Seated Pelvic Tilt with Gentle Pull', sets: '2 sets', reps: '8 reps (2s hold)', rest: '40s rest', intensity: 'Light (18 N)' },
      { name: 'Cat-Cow Spinal & Pelvic Flow', sets: '2 sets', reps: '6 breath cycles', rest: '30s rest', intensity: 'Bodyweight' },
    ],
  },
  high: {
    id: 'high',
    label: 'High Fatigue / Exhausted',
    intensity: 'Ultra-Low (0–12 N Gentle Stretch)',
    duration: '4 min',
    targetReps: 4,
    isAdapted: true,
    exercises: [
      { name: 'Diaphragmatic Pelvic Floor Drop', sets: '2 sets', reps: '4 deep breaths', rest: '30s rest', intensity: 'Zero Load (0 N)' },
      { name: 'Supine Butterfly Hip Release', sets: '1 set', reps: '60s gentle hold', rest: 'No strain', intensity: 'Zero Load (0 N)' },
      { name: 'Light Band Assisted Hamstring Stretch', sets: '1 set', reps: '4 reps / leg', rest: '30s rest', intensity: 'Ultra-Light (8 N)' },
    ],
  },
};

export const CHECKIN_RESPONSE_MATRIX = [
  {
    id: 'no_time',
    userResponse: 'I had no time',
    systemResponse: 'Suggest a shorter activity',
    actionTitle: '2-Minute Express Pelvic & Hip Reset',
    actionSummary: 'Suggested shorter activity: 1 set × 6 standing pelvic tilts + 60s light band shoulder-pelvic opener (0% streak penalty).',
    intensity: 'Light (10–16 N)',
    reps: '6 reps × 1 set (2 min)',
    isAdapted: true,
    targetReps: 6,
  },
  {
    id: 'tired',
    userResponse: 'I felt tired',
    systemResponse: 'Offer a lower-intensity alternative',
    actionTitle: 'Low-Intensity Fatigue Recovery Flow',
    actionSummary: 'Lowered target band force to 8–18 N: 2 sets × 5 slow seated pelvic tilts + supine breathing release.',
    intensity: 'Very Low (8–18 N)',
    reps: '5 reps × 2 sets (5 min)',
    isAdapted: true,
    targetReps: 5,
  },
  {
    id: 'discomfort',
    userResponse: 'I experienced discomfort',
    systemResponse: 'Stop the activity and show appropriate safety guidance',
    actionTitle: 'Activity Stopped — Pelvic Safety Guidance',
    actionSummary: 'Live band stream paused immediately. Remove band tension, rest in knees-bent supine position, and avoid forceful contractions until pain-free.',
    intensity: 'STOPPED (0 N)',
    reps: '0 reps — Rest & Monitor',
    isAdapted: true,
    targetReps: 0,
    safetyChecklist: [
      'Stop resistance pulls immediately and unclip the band.',
      'Lie on your back with knees bent or rest in Child’s Pose for 3 minutes.',
      'Use slow belly breathing (4s inhale, 6s exhale) to relax pelvic tension.',
      'Consult your gynecologist/physio if sharp pelvic pain, dizziness, or heavy bleeding persists.',
    ],
  },
  {
    id: 'forgot',
    userResponse: 'I forgot',
    systemResponse: 'Offer a reminder',
    actionTitle: 'Gentle Daily Reminder Scheduled',
    actionSummary: 'No guilt, streak protected! Set a gentle daily reminder time below so tomorrow’s 5-minute check-in pops up automatically.',
    intensity: 'Reminder Ready',
    reps: 'Habit Streak Protected',
    isAdapted: false,
    targetReps: 10,
  },
  {
    id: 'completed',
    userResponse: 'I completed it',
    systemResponse: 'Record the session and review progress',
    actionTitle: 'Session Recorded & Progress Updated',
    actionSummary: 'Saved today’s exercise reps, band intensity, and cycle phase into your Exercise & Hormonal History log.',
    intensity: 'Logged to History',
    reps: 'Progress Updated',
    isAdapted: false,
    targetReps: 12,
  },
];

export const SYMPTOM_CAUSE_EFFECT_DB = {
  Cramps: {
    cause: 'Elevated uterine prostaglandins + pelvic floor guarding during menstrual shedding.',
    effect: 'Lower abdominal tightening and reduced tolerance for high-tension core pulls.',
    exerciseTip: 'Switch to 0–10 N diaphragmatic pelvic drops & supine knee-to-chest sways.',
  },
  Fatigue: {
    cause: 'Estrogen & progesterone drop, iron depletion, or PCOS insulin-energy fluctuations.',
    effect: 'Slower neuromuscular recovery and higher perceived exertion during resistance sets.',
    exerciseTip: 'Reduce band load by 50% (10–18 N) and drop to 4–6 controlled reps.',
  },
  Bloating: {
    cause: 'Progesterone-driven water retention and slower gut motility in late luteal phase.',
    effect: 'Core bracing feels tight or uncomfortable under heavy intra-abdominal pressure.',
    exerciseTip: 'Favor gentle seated pelvic tilts and Cat-Cow mobility over heavy holds.',
  },
  'Mood Swings': {
    cause: 'Serotonin dips paired with fluctuating estrogen/progesterone and cortisol sensitivity.',
    effect: 'Lower motivation and higher sensitivity to harsh streak penalties.',
    exerciseTip: 'Use 2-minute micro-habit wins to boost endorphins without pressure.',
  },
  'Irregular Cycle (PCOS)': {
    cause: 'Androgen elevation & insulin resistance delaying follicular maturation / ovulation.',
    effect: 'Unpredictable cycle gaps (>35 days) and sudden energy or flare-up shifts.',
    exerciseTip: 'Steady low-to-moderate resistance (3–4x/week) improves insulin sensitivity.',
  },
  'Pelvic Heaviness': {
    cause: 'Pelvic floor muscle fatigue or localized vascular congestion around menstruation.',
    effect: 'Standing high-load exercises increase downward pelvic pressure.',
    exerciseTip: 'Perform supine glute bridges and zero-load pelvic floor relaxation.',
  },
};

export const INITIAL_PERIOD_RECORDS = [
  { id: 'p1', startDate: '2026-08-22', endDate: '2026-08-27', flow: 'Medium', symptoms: ['Fatigue', 'Bloating'] },
  { id: 'p2', startDate: '2026-09-24', endDate: '2026-09-29', flow: 'Heavy', symptoms: ['Cramps', 'Fatigue', 'Irregular Cycle (PCOS)'] },
  { id: 'p3', startDate: '2026-10-28', endDate: '2026-11-02', flow: 'Medium', symptoms: ['Cramps', 'Mood Swings', 'Pelvic Heaviness'] },
];

export const INITIAL_EXERCISE_RECORDS = [
  {
    id: 'ex1',
    date: '2026-11-26',
    routine: 'Banded Pelvic Floor Bridge',
    intensity: 'Moderate (45 N)',
    repsCompleted: 12,
    formScore: 94,
    fatigueLevel: 'Low Fatigue',
    cyclePhase: 'Luteal Phase',
    userResponse: 'I completed it',
  },
  {
    id: 'ex2',
    date: '2026-11-27',
    routine: 'Low-Intensity Fatigue Recovery Flow',
    intensity: 'Very Low (12 N)',
    repsCompleted: 6,
    formScore: 91,
    fatigueLevel: 'High Fatigue',
    cyclePhase: 'Late Luteal Phase',
    userResponse: 'I felt tired',
  },
];

export const INITIAL_HORMONAL_LOGS = [
  {
    id: 'h1',
    date: '2026-11-24',
    cycleDay: 'Day 28',
    phase: 'Late Luteal',
    estrogenLevel: 'Dropping',
    progesteroneLevel: 'Declining',
    symptoms: ['Bloating', 'Fatigue'],
    effectNote: 'Progesterone dip triggered mild fatigue; stepped down to 15 N gentle band reps.',
  },
  {
    id: 'h2',
    date: '2026-11-28',
    cycleDay: 'Day 32',
    phase: 'Pre-Menstrual / PCOS Extended',
    estrogenLevel: 'Low',
    progesteroneLevel: 'Low',
    symptoms: ['Mood Swings', 'Irregular Cycle (PCOS)'],
    effectNote: 'Extended cycle window detected; prioritized restorative stretching and sleep.',
  },
];

export function analyzeCycleHistory(records) {
  if (!records || records.length === 0) {
    return {
      avgCycleDays: 28,
      avgDurationDays: 5,
      isIrregular: false,
      lastStart: null,
      cycleDayToday: 1,
      currentPhase: 'Follicular Phase',
      hormonalProfile: 'Estrogen rising • Steadily improving energy',
      nextPeriods: [],
    };
  }

  const sorted = [...records].sort((a, b) => new Date(a.startDate) - new Date(b.startDate));
  const gaps = [];
  for (let i = 1; i < sorted.length; i++) {
    const diff = Math.round(
      (new Date(sorted[i].startDate) - new Date(sorted[i - 1].startDate)) / (1000 * 60 * 60 * 24)
    );
    if (diff > 14 && diff < 90) gaps.push(diff);
  }

  const avgCycleDays = gaps.length
    ? Math.round(gaps.reduce((sum, g) => sum + g, 0) / gaps.length)
    : 30;

  const durations = sorted.map((r) => {
    if (!r.endDate) return 5;
    const d = Math.round((new Date(r.endDate) - new Date(r.startDate)) / (1000 * 60 * 60 * 24)) + 1;
    return d > 0 && d <= 12 ? d : 5;
  });
  const avgDurationDays = Math.round(durations.reduce((s, d) => s + d, 0) / durations.length);

  const minGap = gaps.length ? Math.min(...gaps) : avgCycleDays;
  const maxGap = gaps.length ? Math.max(...gaps) : avgCycleDays;
  const isIrregular = avgCycleDays > 35 || avgCycleDays < 21 || maxGap - minGap > 7;

  const lastRecord = sorted[sorted.length - 1];
  const lastStart = new Date(lastRecord.startDate + 'T00:00:00');
  const today = new Date();
  const cycleDayToday = Math.max(
    1,
    Math.floor((today - lastStart) / (1000 * 60 * 60 * 24)) + 1
  );

  let currentPhase = 'Luteal Phase';
  let hormonalProfile = 'Progesterone dominant • Moderate/low band intensity recommended';
  if (cycleDayToday <= avgDurationDays) {
    currentPhase = 'Menstrual Phase';
    hormonalProfile = 'Estrogen & Progesterone low • Favor gentle stretch & zero-strain reps';
  } else if (cycleDayToday <= Math.round(avgCycleDays * 0.46)) {
    currentPhase = 'Follicular Phase';
    hormonalProfile = 'Estrogen rising • Higher strength & band resistance tolerance';
  } else if (cycleDayToday <= Math.round(avgCycleDays * 0.56)) {
    currentPhase = 'Ovulatory Window';
    hormonalProfile = 'Estrogen & LH peak • Peak coordination, guard knee/pelvic stability';
  } else if (cycleDayToday > avgCycleDays) {
    currentPhase = 'Extended / Delayed Window (PCOS Watch)';
    hormonalProfile = 'Hormonal fluctuation likely • Use adaptive low-fatigue resistance';
  }

  const nextPeriods = [1, 2, 3].map((step) => {
    const start = new Date(lastStart);
    start.setDate(start.getDate() + avgCycleDays * step);
    while (start < new Date(today.getFullYear(), today.getMonth(), today.getDate())) {
      start.setDate(start.getDate() + avgCycleDays);
    }
    const end = new Date(start);
    end.setDate(end.getDate() + avgDurationDays - 1);
    const daysAway = Math.round(
      (start - new Date(today.getFullYear(), today.getMonth(), today.getDate())) / (1000 * 60 * 60 * 24)
    );
    return {
      cycleNumber: step,
      predictedStart: start.toISOString().slice(0, 10),
      predictedEnd: end.toISOString().slice(0, 10),
      daysAway,
      windowVariance: isIrregular ? '±4–6 days (PCOS variance)' : '±2 days',
    };
  });

  return {
    avgCycleDays,
    avgDurationDays,
    isIrregular,
    lastStart: lastRecord.startDate,
    cycleDayToday,
    currentPhase,
    hormonalProfile,
    nextPeriods,
  };
}
