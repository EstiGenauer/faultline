// Compressed day/night curve (03 §5): one simulated "day" every periodMinutes.
//
// Phase 0 is midnight (the quietest moment), phase 0.5 is noon (the peak).
// The curve follows the wall clock, not the start of the k6 run, so a restarted
// k6 picks up exactly where the old one stopped and the curve has no jump.

// Share of the peak rate at a phase in [0, 1). `trough` is the share at midnight.
export function dayFactor(phase, trough) {
  return trough + (1 - trough) * (1 - Math.cos(2 * Math.PI * phase)) / 2;
}

export function phaseAt(epochMs, periodMinutes) {
  const periodMs = periodMinutes * 60 * 1000;
  return (((epochMs % periodMs) + periodMs) % periodMs) / periodMs;
}

// Expected sessions per second right now (exported as a gauge so Prometheus can
// tell "customers are quiet" from "the traffic generator is broken", 02 §4.3.1).
export function expectedPerSecond(peakPerMinute, trough, periodMinutes, epochMs) {
  return (peakPerMinute * dayFactor(phaseAt(epochMs, periodMinutes), trough)) / 60;
}

// Stages for a ramping-arrival-rate scenario with timeUnit '1m'.
// Returns { startRate, stages } to spread into the scenario.
export function dayNightStages({ peakPerMinute, trough, periodMinutes, cycles, stepMinutes, startMs }) {
  if (!(trough > 0 && trough <= 1)) throw new Error('curve: trough must be in (0, 1]');
  if (periodMinutes % stepMinutes !== 0) throw new Error('curve: periodMinutes must be a multiple of stepMinutes');
  const rateAt = (ms) => Math.max(1, Math.round(peakPerMinute * dayFactor(phaseAt(ms, periodMinutes), trough)));
  const count = (cycles * periodMinutes) / stepMinutes;
  const stages = [];
  for (let i = 1; i <= count; i++) {
    stages.push({ target: rateAt(startMs + i * stepMinutes * 60 * 1000), duration: `${stepMinutes}m` });
  }
  return { startRate: rateAt(startMs), stages };
}
