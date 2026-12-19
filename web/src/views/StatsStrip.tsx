import type { Stats } from '../types/api';

interface StatsStripProps {
  stats: Stats;
}

export function StatsStrip({ stats }: StatsStripProps) {
  return (
    <section className="stats-strip" aria-label="Nightly impact counters">
      <div className="stat-card stat-primary">
        <div className="stat-value">{stats.peopleCovered}</div>
        <div className="stat-label">People covered tonight</div>
        <div className="stat-note">{stats.assumptions.peopleCovered}</div>
      </div>
      <div className="stat-card">
        <div className="stat-value">{stats.deliveries}</div>
        <div className="stat-label">Completed deliveries</div>
      </div>
      <div className="stat-card">
        <div className="stat-value">{stats.doubleClaimsPrevented}</div>
        <div className="stat-label">Double-claims prevented</div>
      </div>
      <div className="stat-card">
        <div className="stat-value">{stats.autoReassigned}</div>
        <div className="stat-label">Auto-reassigned</div>
      </div>
    </section>
  );
}
