import { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Crosshair,
  Globe,
  History,
  MoreHorizontal,
  Search,
  Trash2,
} from "lucide-react";
import type { NavTab, UiOverview } from "../types";

interface DashboardTabProps {
  overview: UiOverview;
  onStartReading: () => void;
  onOpenCalibration: () => void;
  onOpenCameraPrompt: () => void;
  onSelectSessionReport: (sessionId: string) => void;
  onDeleteSession: (sessionId: string) => void;
  onNavigateTab: (tab: NavTab) => void;
}

const HEATMAP_COLORS: Record<number, string> = {
  0: "#1a1a20",
  1: "#3b296d",
  2: "#6d4aff",
  3: "#8e6eff",
  4: "#c4b5fd",
};

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const SLOTS = ["9am", "12pm", "3pm", "6pm", "9pm", "12am"];

function formatClock(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  return `${mins}:${rem.toString().padStart(2, "0")}`;
}

export function DashboardTab({
  overview,
  onStartReading,
  onOpenCalibration,
  onOpenCameraPrompt,
  onSelectSessionReport,
  onDeleteSession,
  onNavigateTab,
}: DashboardTabProps) {
  const [scope, setScope] = useState<"session" | "week" | "all">("session");
  const [searchOpen, setSearchOpen] = useState(false);
  const [query, setQuery] = useState("");

  const activeSession = overview.session;
  const latestHistory = overview.history[0] ?? null;
  const doc = overview.document;

  // Compute primary Hero KPI cleanly from real live or recent session state
  const heroMetrics = useMemo(() => {
    if (scope === "session" && activeSession) {
      const pct = activeSession.estimated_coverage * 100;
      const whole = Math.floor(pct);
      const dec = (pct - whole).toFixed(1).slice(1); // ".x"
      const coveredWords = overview.progress?.covered_words ?? 0;
      const totalWords = overview.progress?.total_words ?? doc?.word_count ?? 0;
      return {
        eyebrow: "Estimated article coverage",
        whole: `${whole}`,
        frac: `${dec}%`,
        badge: activeSession.tracking_quality.toUpperCase(),
        subLabel: "Words covered:",
        subValue: `${coveredWords.toLocaleString()} / ${totalWords.toLocaleString()}`,
      };
    }

    if (scope === "all" && overview.history.length > 0) {
      const avgCov =
        (overview.history.reduce((acc, h) => acc + h.estimated_coverage, 0) /
          overview.history.length) *
        100;
      const whole = Math.floor(avgCov);
      const dec = (avgCov - whole).toFixed(1).slice(1);
      return {
        eyebrow: "Average session coverage",
        whole: `${whole}`,
        frac: `${dec}%`,
        badge: `${overview.history.length} sessions`,
        subLabel: "Learned speed:",
        subValue: `${Math.round(overview.settings.preferred_reading_speed_wpm)} WPM`,
      };
    }

    if (latestHistory) {
      const pct = latestHistory.estimated_coverage * 100;
      const whole = Math.floor(pct);
      const dec = (pct - whole).toFixed(1).slice(1);
      return {
        eyebrow: "Last session coverage",
        whole: `${whole}`,
        frac: `${dec}%`,
        badge: latestHistory.tracking_quality.toUpperCase(),
        subLabel: "Reading speed:",
        subValue: `${Math.round(latestHistory.current_reading_speed)} WPM`,
      };
    }

    const wpm = Math.round(overview.settings.preferred_reading_speed_wpm);
    return {
      eyebrow: "Reading speed profile",
      whole: `${wpm}`,
      frac: " WPM",
      badge: overview.calibrated ? "CALIBRATED" : "READY",
      subLabel: doc ? "Detected article:" : "Status:",
      subValue: doc ? `${doc.word_count.toLocaleString()} words` : "Open an article in Chrome",
    };
  }, [scope, activeSession, latestHistory, overview, doc]);

  // Real 3-part proportion bar values (Covered / Active vs Partial / Lines vs Remaining / Away)
  const breakdown = useMemo(() => {
    const covPct = activeSession
      ? Math.round(activeSession.estimated_coverage * 100)
      : latestHistory
        ? Math.round(latestHistory.estimated_coverage * 100)
        : 0;
    const totalParas = overview.progress?.total_paragraphs ?? doc?.paragraph_count ?? 0;
    const covParas = overview.progress?.covered_paragraphs ?? 0;
    const paraPct = totalParas > 0 ? Math.round((covParas / totalParas) * 100) : 0;
    const remainingPct = Math.max(0, 100 - covPct);

    return {
      activeDuration: activeSession
        ? formatClock(activeSession.active_duration)
        : latestHistory
          ? formatClock(latestHistory.active_duration)
          : "0:00",
      targetDuration: doc
        ? formatClock(doc.estimated_reading_seconds)
        : `${Math.round(overview.settings.preferred_reading_speed_wpm)} WPM`,
      coveredPct: covPct,
      paragraphPct: paraPct,
      remainingPct,
    };
  }, [activeSession, latestHistory, overview, doc]);

  const filteredHistory = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = q
      ? overview.history.filter((h) => h.title.toLowerCase().includes(q))
      : overview.history;
    return list.slice(0, 5);
  }, [overview.history, query]);

  const greetingSubject = doc
    ? doc.title.length > 34
      ? `${doc.title.slice(0, 34)}…`
      : doc.title
    : overview.extension_connected
      ? "Chrome Connected"
      : "Reading Companion";

  const chartData = overview.pace_series;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {/* Greeting Row */}
      <div className="greeting-row">
        <h1 className="greeting-heading">
          Ready to read, <span className="greeting-muted">{greetingSubject}</span>
        </h1>
        <div className="segment-switch">
          {(["session", "week", "all"] as const).map((s) => (
            <button
              key={s}
              type="button"
              className={`segment-btn ${scope === s ? "active" : ""}`}
              onClick={() => setScope(s)}
            >
              {s === "session" ? "Session" : s === "week" ? "Recent" : "All"}
            </button>
          ))}
        </div>
      </div>

      {/* Hero Split */}
      <section className="hero-grid">
        <div>
          <div className="eyebrow">{heroMetrics.eyebrow}</div>
          <div className="hero-kpi-line">
            <span className="hero-kpi-main">{heroMetrics.whole}</span>
            <span className="hero-kpi-frac">{heroMetrics.frac}</span>
            <span className="hero-delta">{heroMetrics.badge}</span>
          </div>
          <div className="hero-subline">
            {heroMetrics.subLabel} <strong>{heroMetrics.subValue}</strong>
          </div>
          <div className="hero-cta-row">
            <button
              type="button"
              className="pill-btn-white"
              onClick={onStartReading}
              disabled={!doc && !activeSession}
              title={doc ? "Start or view reading session" : "Open an article in Chrome first"}
            >
              <span>{activeSession ? "Active Session" : "Start Reading"}</span>
              <ArrowRight size={14} />
            </button>
            <button type="button" className="pill-btn-white" onClick={onOpenCalibration}>
              <span>Calibrate</span>
              <Crosshair size={14} />
            </button>
            <button
              type="button"
              className="icon-circle-btn"
              onClick={onOpenCameraPrompt}
              title="Camera consent and settings"
            >
              <MoreHorizontal size={16} />
            </button>
          </div>
        </div>

        {/* Right Hero Proportion Visualization */}
        <div className="proportion-panel">
          <div className="proportion-columns">
            <div className="prop-col">
              <div className="prop-top-value">{breakdown.activeDuration} active</div>
              <div className="prop-baseline-row">
                <div className="prop-dashed-line" />
              </div>
              <div className="prop-label-row">
                <span className="prop-pct">{breakdown.coveredPct}%</span>
                <span className="prop-name">Covered</span>
              </div>
              <div
                className="solid-violet-bar"
                style={{ opacity: breakdown.coveredPct > 0 ? 1 : 0.35 }}
              />
            </div>

            <div className="prop-col">
              <div className="prop-top-value">{breakdown.targetDuration} target</div>
              <div className="prop-baseline-row">
                <div className="prop-dashed-line" />
                <span className="prop-baseline-badge">Baseline</span>
              </div>
              <div className="prop-label-row">
                <span className="prop-pct">{breakdown.paragraphPct}%</span>
                <span className="prop-name">Paragraphs</span>
              </div>
              <div className="tick-strip" aria-hidden="true">
                {Array.from({ length: 16 }).map((_, i) => (
                  <span
                    key={i}
                    className="tick-pill"
                    style={{
                      opacity:
                        breakdown.paragraphPct === 0
                          ? 0.25
                          : (i / 16) * 100 <= breakdown.paragraphPct
                            ? 1
                            : 0.22,
                    }}
                  />
                ))}
              </div>
            </div>

            <div className="prop-col">
              <div className="prop-top-value" />
              <div className="prop-baseline-row">
                <div className="prop-dashed-line" />
              </div>
              <div className="prop-label-row">
                <span className="prop-pct">{breakdown.remainingPct}%</span>
                <span className="prop-name">Remaining</span>
              </div>
              <div className="tick-strip" aria-hidden="true">
                {Array.from({ length: 8 }).map((_, i) => (
                  <span key={i} className="tick-pill muted" />
                ))}
              </div>
            </div>
          </div>

          <div className="prop-footer">
            <span>{doc ? doc.title.slice(0, 26) : "No active article"}</span>
            <span>{overview.calibrated ? "Calibrated viewport" : "Uncalibrated"}</span>
          </div>
        </div>
      </section>

      {/* Bottom 3-Card Bento Grid */}
      <section className="bento-grid-3">
        {/* Card 1: Recharts Smooth Pace & Baseline Spline */}
        <article className="bento-card">
          <div className="card-header">
            <div className="card-title-group">
              <span className="card-icon-badge">
                <Activity size={13} />
              </span>
              <span>Reading Pace</span>
            </div>
            <button
              type="button"
              className="icon-circle-btn"
              style={{ width: 30, height: 30 }}
              onClick={() => onNavigateTab("reports")}
              title="Open detailed reports"
            >
              <MoreHorizontal size={14} />
            </button>
          </div>

          <div className="legend-row">
            <span className="legend-item">
              <span className="swatch" style={{ background: "var(--lime)" }} />
              <span>Reading WPM</span>
            </span>
            <span className="legend-item">
              <span className="swatch" style={{ background: "#52525b" }} />
              <span>Target WPM</span>
            </span>
          </div>

          <div style={{ width: "100%", height: 195 }}>
            {chartData.length === 0 ? (
              <div
                style={{
                  height: "100%",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  textAlign: "center",
                  color: "var(--text-secondary)",
                  fontSize: 12,
                  padding: "0 16px",
                }}
              >
                Complete reading sessions to plot your real WPM curve against your target baseline.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 10, right: 8, left: -24, bottom: 0 }}>
                  <defs>
                    <linearGradient id="limePaceFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#b5e642" stopOpacity={0.22} />
                      <stop offset="100%" stopColor="#b5e642" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#1e1e24" vertical={false} strokeDasharray="3 3" />
                  <XAxis
                    dataKey="label"
                    tick={{ fill: "#71717a", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    tick={{ fill: "#71717a", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    cursor={{ stroke: "#3f3f46", strokeDasharray: "4 4" }}
                    content={({ active, payload }) => {
                      if (!active || !payload || payload.length === 0) return null;
                      const pt = payload[0]?.payload as (typeof chartData)[number] | undefined;
                      if (!pt) return null;
                      return (
                        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                          <div
                            style={{
                              background: "#1c1c22",
                              border: "1px solid #2e2e38",
                              borderRadius: 10,
                              padding: "5px 10px",
                              fontSize: 11,
                              color: "#ffffff",
                              display: "flex",
                              alignItems: "center",
                              gap: 6,
                            }}
                          >
                            <span style={{ width: 2, height: 12, background: "var(--lime)" }} />
                            <span>{Math.round(pt.reading_wpm)} WPM</span>
                          </div>
                          <div
                            style={{
                              background: "#1c1c22",
                              border: "1px solid #2e2e38",
                              borderRadius: 10,
                              padding: "5px 10px",
                              fontSize: 11,
                              color: "#a1a1aa",
                              display: "flex",
                              alignItems: "center",
                              gap: 6,
                            }}
                          >
                            <span style={{ width: 2, height: 12, background: "#71717a" }} />
                            <span>{Math.round(pt.baseline_wpm)} WPM target</span>
                          </div>
                        </div>
                      );
                    }}
                  />
                  <ReferenceLine
                    y={overview.settings.preferred_reading_speed_wpm}
                    stroke="#3f3f46"
                    strokeDasharray="4 4"
                  />
                  <Line
                    type="monotone"
                    dataKey="baseline_wpm"
                    stroke="#52525b"
                    strokeWidth={1.5}
                    strokeDasharray="4 4"
                    dot={false}
                  />
                  <Area
                    type="monotone"
                    dataKey="reading_wpm"
                    stroke="#b5e642"
                    strokeWidth={2}
                    fill="url(#limePaceFill)"
                    activeDot={{ r: 4, fill: "#b5e642", stroke: "#050507", strokeWidth: 2 }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </article>

        {/* Card 2: Activity by Time Heatmap */}
        <article className="bento-card">
          <div className="card-header">
            <div className="card-title-group">
              <span className="card-icon-badge">
                <Globe size={13} />
              </span>
              <span>Activity by time</span>
            </div>
            <button
              type="button"
              className="icon-circle-btn"
              style={{ width: 30, height: 30 }}
              onClick={() => onNavigateTab("reports")}
              title="View full session reports"
            >
              <ArrowUpRight size={14} />
            </button>
          </div>

          <div>
            <div className="heatmap-days">
              {DAYS.map((d) => (
                <span key={d} className="heatmap-day-lbl">
                  {d}
                </span>
              ))}
            </div>
            <div className="heatmap-wrap">
              <div className="heatmap-slots">
                {SLOTS.map((s) => (
                  <span key={s} className="heatmap-slot-lbl">
                    {s}
                  </span>
                ))}
              </div>
              <div className="heatmap-cells">
                {overview.activity_heatmap.map((cell) => (
                  <div
                    key={`${cell.day}-${cell.slot}`}
                    className="heatmap-cell"
                    style={{ background: HEATMAP_COLORS[cell.level] ?? HEATMAP_COLORS[0] }}
                    title={`${cell.day} ${cell.slot}: ${cell.minutes.toFixed(1)} min`}
                  />
                ))}
              </div>
            </div>
          </div>

          <div className="heatmap-legend">
            <span>Less</span>
            {[0, 1, 2, 3, 4].map((lvl) => (
              <span
                key={lvl}
                className="heatmap-legend-sq"
                style={{ background: HEATMAP_COLORS[lvl] }}
              />
            ))}
            <span>More</span>
          </div>
        </article>

        {/* Card 3: Recent Sessions */}
        <article className="bento-card">
          <div className="card-header">
            <div className="card-title-group">
              <span className="card-icon-badge">
                <History size={13} />
              </span>
              <span>Recent sessions</span>
            </div>
            <button
              type="button"
              className="icon-circle-btn"
              style={{ width: 30, height: 30 }}
              onClick={() => setSearchOpen((v) => !v)}
              title="Filter recent sessions"
            >
              <Search size={14} />
            </button>
          </div>

          {searchOpen && (
            <input
              className="input-dark"
              placeholder="Filter articles..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          )}

          {filteredHistory.length === 0 ? (
            <div
              style={{
                flex: 1,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                textAlign: "center",
                color: "var(--text-secondary)",
                fontSize: 12,
                padding: "24px 12px",
              }}
            >
              No reading sessions recorded yet. Open an article in Chrome and click Start Reading.
            </div>
          ) : (
            <div className="session-list">
              {filteredHistory.map((item) => {
                const dotColor =
                  item.tracking_quality === "good"
                    ? "var(--lime)"
                    : item.tracking_quality === "fair"
                      ? "var(--violet-soft)"
                      : "#71717a";
                return (
                  <div
                    key={item.session_id}
                    className="session-row"
                    onClick={() => onSelectSessionReport(item.session_id)}
                  >
                    <span className="session-name" title={item.title}>
                      {item.title}
                    </span>
                    <span className="quality-pill">
                      <span className="inline-dot" style={{ background: dotColor }} />
                      {item.tracking_quality}
                    </span>
                    <span className="session-metric">
                      {Math.round(item.estimated_coverage * 100)}%
                    </span>
                    <button
                      type="button"
                      className="icon-circle-btn"
                      style={{ width: 26, height: 26, border: "none", background: "transparent" }}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        onDeleteSession(item.session_id);
                      }}
                      title="Delete session"
                    >
                      <Trash2 size={13} color="#71717a" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </article>
      </section>
    </div>
  );
}
