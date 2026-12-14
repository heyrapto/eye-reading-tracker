import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowRight,
  Camera,
  CheckCircle2,
  Download,
  Eye,
  Pause,
  Play,
  RotateCcw,
  Square,
  Trash2,
} from "lucide-react";
import { api } from "../api";
import type { ReadingReport, SettingsData, UiOverview } from "../types";

function formatClock(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  return `${mins}:${rem.toString().padStart(2, "0")}`;
}

export function ArticleTab({
  overview,
  onStartReading,
  onOpenCalibration,
}: {
  overview: UiOverview;
  onStartReading: () => void;
  onOpenCalibration: () => void;
}) {
  const doc = overview.document;
  if (!doc) {
    return (
      <div className="bento-card" style={{ padding: 32, alignItems: "flex-start" }}>
        <h2 style={{ margin: 0, fontSize: 22, fontWeight: 500 }}>No article detected yet</h2>
        <p style={{ margin: 0, color: "var(--text-secondary)", fontSize: 13, lineHeight: 1.6 }}>
          Open any article in Google Chrome and click the Reading Tracker extension icon to extract
          its paragraphs, Unicode word tokens, and reading duration estimate.
        </p>
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="bento-card" style={{ padding: 24 }}>
        <div className="eyebrow">Detected browser article</div>
        <h2 style={{ margin: 0, fontSize: 24, fontWeight: 500, letterSpacing: "-0.02em" }}>
          {doc.title}
        </h2>
        <div style={{ color: "var(--text-secondary)", fontSize: 13, wordBreak: "break-all" }}>
          {doc.url}
        </div>
        <div className="hero-cta-row">
          <button type="button" className="pill-btn-white" onClick={onStartReading}>
            <span>Start Reading</span>
            <ArrowRight size={14} />
          </button>
          <button type="button" className="pill-btn-dark" onClick={onOpenCalibration}>
            <span>Calibration Status</span>
          </button>
        </div>
      </div>

      <div className="bento-grid-3">
        <div className="bento-card">
          <div className="eyebrow">Word &amp; structure</div>
          <div className="hero-kpi-main" style={{ fontSize: 36 }}>
            {doc.word_count.toLocaleString()}
            <span className="hero-kpi-frac" style={{ fontSize: 22 }}> words</span>
          </div>
          <div className="hero-subline">
            {doc.paragraph_count} paragraphs • {doc.sentence_count} sentences
          </div>
        </div>

        <div className="bento-card">
          <div className="eyebrow">Estimated reading duration</div>
          <div className="hero-kpi-main" style={{ fontSize: 36 }}>
            {formatClock(doc.estimated_reading_seconds)}
          </div>
          <div className="hero-subline">
            Based on <strong>{Math.round(doc.reading_speed_wpm)} WPM</strong> profile
          </div>
        </div>

        <div className="bento-card">
          <div className="eyebrow">Sentence &amp; lexical profile</div>
          <div className="hero-kpi-main" style={{ fontSize: 36 }}>
            {doc.average_sentence_length.toFixed(1)}
            <span className="hero-kpi-frac" style={{ fontSize: 20 }}> words/sent</span>
          </div>
          <div className="hero-subline">
            Complexity index: <strong>{Math.round(doc.complexity_score * 100)}%</strong>
          </div>
        </div>
      </div>
    </div>
  );
}

export function CalibrationTab({
  overview,
  onOpenCameraPrompt,
  onClearCalibration,
  onTogglePreview,
}: {
  overview: UiOverview;
  onOpenCameraPrompt: () => void;
  onClearCalibration: () => void;
  onTogglePreview: (enabled: boolean) => void;
}) {
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const previewEnabled = overview.settings.show_camera_preview || overview.camera.preview_enabled;

  useEffect(() => {
    if (!previewEnabled || !overview.camera.running) {
      setPreviewUrl(null);
      return;
    }
    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const res = await api.getPreviewFrame();
        if (!cancelled && res.available && res.image_data_url) {
          setPreviewUrl(res.image_data_url);
        }
      } catch {
        // ignore transient frame read errors
      }
    }, 180);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [previewEnabled, overview.camera.running]);

  const prof = overview.calibration_profile;
  const gaze = overview.latest_gaze;
  const vp = overview.viewport;
  const gazeNormX =
    gaze && vp && vp.width > 0 ? Math.min(1, Math.max(0, gaze.x / vp.width)) : null;
  const gazeNormY =
    gaze && vp && vp.height > 0 ? Math.min(1, Math.max(0, gaze.y / vp.height)) : null;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="bento-card" style={{ padding: 22 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div>
            <div className="eyebrow">9-Point Calibration &amp; Holdout Validation</div>
            <div style={{ fontSize: 14, color: "var(--text-secondary)" }}>
              Enable the camera, open an article tab in Chrome, and click{" "}
              <strong style={{ color: "#fff" }}>9-Point Calibration</strong> in the extension popup
              to render targets over your article viewport.
            </div>
          </div>
          <div style={{ display: "flex", gap: 10 }}>
            <button type="button" className="pill-btn-white" onClick={onOpenCameraPrompt}>
              <Camera size={14} />
              <span>{overview.camera.running ? "Camera Active" : "Enable Camera"}</span>
            </button>
            <button type="button" className="pill-btn-dark" onClick={onClearCalibration}>
              <RotateCcw size={14} />
              <span>Reset Profile</span>
            </button>
          </div>
        </div>
      </div>

      <div className="bento-grid-3">
        <div className="bento-card">
          <div className="eyebrow">Camera &amp; Face Test</div>
          <div className="hero-kpi-main" style={{ fontSize: 30 }}>
            {overview.camera.running
              ? overview.camera.face_detected && overview.camera.face_count === 1
                ? "Ready"
                : overview.camera.face_count > 1
                  ? "2+ Faces"
                  : "No Face"
              : "Camera Off"}
          </div>
          <div className="hero-subline">
            {overview.camera.running
              ? `Eyes ${Math.round(overview.camera.eye_visibility * 100)}% • Light ${Math.round(overview.camera.lighting_score * 100)}%`
              : "Click Enable Camera to test face & lighting"}
          </div>
        </div>

        <div className="bento-card">
          <div className="eyebrow">Calibration Quality</div>
          <div className="hero-kpi-main" style={{ fontSize: 30, textTransform: "capitalize" }}>
            {overview.calibrated && prof ? prof.quality : "Uncalibrated"}
          </div>
          <div className="hero-subline">
            {prof
              ? `Mean ${prof.mean_error_px.toFixed(1)} px • Med ${prof.median_error_px.toFixed(1)} px`
              : "No active profile for this viewport"}
          </div>
        </div>

        <div className="bento-card">
          <div className="eyebrow">Holdout Confidence</div>
          <div className="hero-kpi-main" style={{ fontSize: 30 }}>
            {prof ? `${Math.round(prof.confidence * 100)}%` : "—"}
          </div>
          <div className="hero-subline">
            {prof ? `${prof.validation_sample_count} unseen validation points` : "Run calibration in Chrome"}
          </div>
        </div>
      </div>

      <div className="bento-grid-2">
        <div className="bento-card">
          <div className="card-header">
            <div className="card-title-group">
              <span className="card-icon-badge">
                <Eye size={13} />
              </span>
              <span>Visual Gaze Debugger</span>
            </div>
            <span style={{ fontSize: 12, color: "var(--text-secondary)" }}>
              {gaze
                ? `(${Math.round(gaze.x)}, ${Math.round(gaze.y)}) • ${gaze.status.replaceAll("_", " ")}`
                : overview.tracking_status.replaceAll("_", " ")}
            </span>
          </div>

          <div
            style={{
              position: "relative",
              height: 220,
              background: "#09090c",
              borderRadius: 14,
              border: "1px solid var(--border-subtle)",
              overflow: "hidden",
            }}
          >
            {[0.1, 0.5, 0.9].map((nx) =>
              [0.12, 0.5, 0.88].map((ny) => (
                <span
                  key={`${nx}-${ny}`}
                  style={{
                    position: "absolute",
                    left: `${nx * 100}%`,
                    top: `${ny * 100}%`,
                    width: 8,
                    height: 8,
                    borderRadius: 9999,
                    border: "1px solid #3f3f4a",
                    transform: "translate(-50%, -50%)",
                  }}
                />
              )),
            )}

            {gazeNormX !== null && gazeNormY !== null && (
              <span
                style={{
                  position: "absolute",
                  left: `${gazeNormX * 100}%`,
                  top: `${gazeNormY * 100}%`,
                  width: 16,
                  height: 16,
                  borderRadius: 9999,
                  background: gaze?.tracking_valid ? "var(--lime)" : "#f59e0b",
                  boxShadow: gaze?.tracking_valid ? "0 0 18px var(--lime)" : "none",
                  transform: "translate(-50%, -50%)",
                  transition: "left 80ms linear, top 80ms linear",
                }}
              />
            )}
          </div>
        </div>

        <div className="bento-card">
          <div className="card-header">
            <div className="card-title-group">
              <span className="card-icon-badge">
                <Camera size={13} />
              </span>
              <span>Optional Camera Preview</span>
            </div>
            <button
              type="button"
              className="pill-btn-dark"
              style={{ padding: "6px 12px", fontSize: 12 }}
              onClick={() => onTogglePreview(!previewEnabled)}
            >
              {previewEnabled ? "Hide Preview" : "Show Preview"}
            </button>
          </div>
          <div
            style={{
              height: 220,
              background: "#09090c",
              borderRadius: 14,
              border: "1px solid var(--border-subtle)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              overflow: "hidden",
              color: "var(--text-secondary)",
              fontSize: 12,
            }}
          >
            {previewUrl ? (
              <img
                src={previewUrl}
                alt="Local webcam preview"
                style={{ width: "100%", height: "100%", objectFit: "contain", transform: "scaleX(-1)" }}
              />
            ) : (
              <span>
                {overview.camera.running
                  ? "Preview hidden (privacy default)."
                  : "Camera is currently off."}
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export function ActiveSessionTab({
  overview,
  onTogglePause,
  onStopSession,
  onStartReading,
}: {
  overview: UiOverview;
  onTogglePause: () => void;
  onStopSession: () => void;
  onStartReading: () => void;
}) {
  const sess = overview.session;
  const doc = overview.document;
  const prog = overview.progress;

  if (!sess || (sess.status !== "active" && sess.status !== "paused")) {
    return (
      <div className="bento-card" style={{ padding: 28, alignItems: "flex-start" }}>
        <h2 style={{ margin: 0, fontSize: 22, fontWeight: 500 }}>No active reading session</h2>
        <p style={{ margin: 0, color: "var(--text-secondary)", fontSize: 13 }}>
          {doc
            ? `Ready to track "${doc.title}" (${doc.word_count.toLocaleString()} words).`
            : "Detect an article in Chrome first to start tracking."}
        </p>
        {doc && (
          <button type="button" className="pill-btn-white" onClick={onStartReading}>
            <span>Start Reading</span>
            <ArrowRight size={14} />
          </button>
        )}
      </div>
    );
  }

  const pct = Math.round(sess.estimated_coverage * 100);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="bento-card" style={{ padding: 24 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div>
            <div className="eyebrow">Live Reading Session • {overview.tracking_status.replaceAll("_", " ")}</div>
            <h2 style={{ margin: 0, fontSize: 22, fontWeight: 500 }}>
              {doc ? doc.title : sess.document_id}
            </h2>
          </div>
          <div style={{ display: "flex", gap: 10 }}>
            <button type="button" className="pill-btn-dark" onClick={onTogglePause}>
              {sess.status === "paused" ? <Play size={14} /> : <Pause size={14} />}
              <span>{sess.status === "paused" ? "Resume" : "Pause"}</span>
            </button>
            <button
              type="button"
              className="pill-btn-white"
              style={{ background: "var(--danger)", color: "#fff" }}
              onClick={onStopSession}
            >
              <Square size={13} />
              <span>Stop &amp; Report</span>
            </button>
          </div>
        </div>

        <div style={{ marginTop: 10 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 6 }}>
            <span style={{ color: "var(--text-secondary)" }}>Estimated article coverage</span>
            <strong>{pct}%</strong>
          </div>
          <div style={{ height: 10, borderRadius: 9999, background: "#1d1d24", overflow: "hidden" }}>
            <div
              style={{
                width: `${pct}%`,
                height: "100%",
                background: "linear-gradient(90deg, var(--violet), var(--lime))",
                transition: "width 250ms ease",
              }}
            />
          </div>
        </div>
      </div>

      {prog && prog.preview_words.length > 0 && (
        <div className="bento-card" style={{ padding: 22 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div className="eyebrow" style={{ marginBottom: 0 }}>
              Live Article Preview • Paragraph{" "}
              {prog.current_paragraph_index !== null ? prog.current_paragraph_index + 1 : 1} of{" "}
              {prog.total_paragraphs}
            </div>
            <span style={{ fontSize: 12, color: "var(--lime)" }}>
              {prog.current_word_index !== null
                ? `Current word #${prog.current_word_index + 1}`
                : "Awaiting fixation"}
            </span>
          </div>
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: "6px 5px",
              lineHeight: 1.7,
              fontSize: 15,
              background: "#09090c",
              border: "1px solid var(--border-subtle)",
              borderRadius: 14,
              padding: 16,
            }}
          >
            {prog.preview_words.map((w) => (
              <span
                key={w.word_index}
                style={{
                  padding: w.is_current ? "1px 6px" : "1px 0",
                  borderRadius: 6,
                  background: w.is_current ? "rgba(124, 92, 255, 0.35)" : "transparent",
                  borderBottom: w.is_current ? "2px solid var(--lime)" : "2px solid transparent",
                  color: w.is_current ? "#ffffff" : w.covered ? "#e4e4e7" : "#686873",
                  fontWeight: w.is_current ? 600 : 400,
                  transition: "all 100ms ease",
                }}
              >
                {w.text}
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="bento-grid-3">
        <div className="bento-card">
          <div className="eyebrow">Active vs Total Time</div>
          <div className="hero-kpi-main" style={{ fontSize: 34 }}>
            {formatClock(sess.active_duration)}
            <span className="hero-kpi-frac" style={{ fontSize: 20 }}>
              {" "}
              / {formatClock(sess.total_duration)}
            </span>
          </div>
          <div className="hero-subline">
            Away time: {formatClock(prog?.away_duration_seconds ?? 0)}
          </div>
        </div>

        <div className="bento-card">
          <div className="eyebrow">Words &amp; Lines Covered</div>
          <div className="hero-kpi-main" style={{ fontSize: 34 }}>
            {prog?.covered_words ?? 0}
            <span className="hero-kpi-frac" style={{ fontSize: 20 }}>
              {" "}
              / {prog?.total_words ?? 0}
            </span>
          </div>
          <div className="hero-subline">
            {prog?.covered_lines ?? 0} lines • Paragraph{" "}
            {prog?.current_paragraph_index !== null && prog?.current_paragraph_index !== undefined
              ? prog.current_paragraph_index + 1
              : "—"}
          </div>
        </div>

        <div className="bento-card">
          <div className="eyebrow">Reading Pace &amp; Quality</div>
          <div className="hero-kpi-main" style={{ fontSize: 34 }}>
            {Math.round(sess.current_reading_speed)}
            <span className="hero-kpi-frac" style={{ fontSize: 20 }}> WPM</span>
          </div>
          <div className="hero-subline" style={{ textTransform: "capitalize" }}>
            Tracking quality: <strong>{sess.tracking_quality}</strong>
          </div>
        </div>
      </div>
    </div>
  );
}

export function ReportsTab({
  report,
  overview,
  onSelectSession,
}: {
  report: ReadingReport | null;
  overview: UiOverview;
  onSelectSession: (sessionId: string) => void;
}) {
  const exportJson = () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `reading-report-${report.session_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!report) {
    return (
      <div className="bento-card" style={{ padding: 28 }}>
        <h2 style={{ margin: 0, fontSize: 22, fontWeight: 500 }}>Select a session report</h2>
        <p style={{ margin: 0, color: "var(--text-secondary)", fontSize: 13 }}>
          Stop an active session or pick any completed session below to inspect its paragraph coverage
          and tracking reliability.
        </p>
        <div className="session-list" style={{ marginTop: 10 }}>
          {overview.history.map((h) => (
            <div
              key={h.session_id}
              className="session-row"
              onClick={() => onSelectSession(h.session_id)}
            >
              <span className="session-name">{h.title}</span>
              <span className="quality-pill">{h.tracking_quality}</span>
              <span className="session-metric">{Math.round(h.estimated_coverage * 100)}%</span>
              <span style={{ fontSize: 12, color: "var(--text-secondary)" }}>Open →</span>
            </div>
          ))}
        </div>
      </div>
    );
  }

  const chartData = report.paragraph_summaries.map((p) => ({
    name: `P${p.paragraph_index + 1}`,
    coverage: p.coverage_percentage,
    status: p.status,
  }));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="bento-card" style={{ padding: 22 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
          <div>
            <div className="eyebrow">Session Report • {report.tracking_quality.toUpperCase()} tracking</div>
            <h2 style={{ margin: 0, fontSize: 22, fontWeight: 500 }}>{report.article_title}</h2>
            <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
              {report.disclaimer}
            </div>
          </div>
          <button type="button" className="pill-btn-white" onClick={exportJson}>
            <Download size={14} />
            <span>Export JSON</span>
          </button>
        </div>
      </div>

      <div className="bento-grid-3">
        <div className="bento-card">
          <div className="eyebrow">Word &amp; Line Coverage</div>
          <div className="hero-kpi-main" style={{ fontSize: 36 }}>
            {Math.round(report.estimated_word_coverage_ratio * 100)}%
          </div>
          <div className="hero-subline">
            {report.estimated_word_coverage_count} / {report.total_words} words •{" "}
            {report.covered_lines_count} lines
          </div>
        </div>

        <div className="bento-card">
          <div className="eyebrow">Duration &amp; Pace</div>
          <div className="hero-kpi-main" style={{ fontSize: 36 }}>
            {Math.round(report.estimated_reading_speed_wpm)}
            <span className="hero-kpi-frac" style={{ fontSize: 20 }}> WPM</span>
          </div>
          <div className="hero-subline">
            Active {formatClock(report.active_reading_duration_seconds)} / Total{" "}
            {formatClock(report.actual_session_duration_seconds)}
          </div>
        </div>

        <div className="bento-card">
          <div className="eyebrow">Skips &amp; Revisits</div>
          <div className="hero-kpi-main" style={{ fontSize: 36 }}>
            {report.revisit_event_count}
            <span className="hero-kpi-frac" style={{ fontSize: 20 }}> revisits</span>
          </div>
          <div className="hero-subline">
            Potential skips:{" "}
            {report.potentially_skipped_paragraphs.length > 0
              ? report.potentially_skipped_paragraphs.map((p) => `P${p + 1}`).join(", ")
              : "None"}
          </div>
        </div>
      </div>

      <div className="bento-card">
        <div className="eyebrow">Per-Paragraph Coverage (%)</div>
        <div style={{ width: "100%", height: 220 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData}>
              <CartesianGrid stroke="#1e1e24" vertical={false} strokeDasharray="3 3" />
              <XAxis dataKey="name" tick={{ fill: "#8e8e93", fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis domain={[0, 100]} tick={{ fill: "#8e8e93", fontSize: 11 }} axisLine={false} tickLine={false} />
              <Tooltip
                contentStyle={{
                  background: "#16161b",
                  border: "1px solid #2c2c36",
                  borderRadius: 10,
                  fontSize: 12,
                }}
              />
              <Bar dataKey="coverage" radius={[6, 6, 0, 0]}>
                {chartData.map((entry, idx) => (
                  <Cell
                    key={idx}
                    fill={
                      entry.coverage >= 60
                        ? "#7c5cff"
                        : entry.coverage > 0
                          ? "#b5e642"
                          : "#272730"
                    }
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}

export function SettingsTab({
  overview,
  onSaveSettings,
  onClearHistory,
}: {
  overview: UiOverview;
  onSaveSettings: (data: SettingsData) => Promise<void>;
  onClearHistory: () => Promise<void>;
}) {
  const [form, setForm] = useState<SettingsData>(overview.settings);
  const [savedNotice, setSavedNotice] = useState(false);

  useEffect(() => {
    setForm(overview.settings);
  }, [overview.settings]);

  const handleSave = async () => {
    await onSaveSettings(form);
    setSavedNotice(true);
    window.setTimeout(() => setSavedNotice(false), 2000);
  };

  return (
    <div className="bento-grid-2">
      <div className="bento-card">
        <h3 style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>Tracking Preferences</h3>

        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12, color: "var(--text-secondary)" }}>
          <span>Preferred Reading Speed (WPM)</span>
          <input
            type="number"
            className="input-dark"
            min={60}
            max={800}
            value={form.preferred_reading_speed_wpm}
            onChange={(e) =>
              setForm({ ...form, preferred_reading_speed_wpm: Number(e.target.value) || 200 })
            }
          />
        </label>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
          <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12, color: "var(--text-secondary)" }}>
            <span>Camera Device Index</span>
            <input
              type="number"
              className="input-dark"
              min={0}
              max={8}
              value={form.camera_index}
              onChange={(e) => setForm({ ...form, camera_index: Number(e.target.value) || 0 })}
            />
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12, color: "var(--text-secondary)" }}>
            <span>Target Processing FPS</span>
            <input
              type="number"
              className="input-dark"
              min={5}
              max={30}
              value={form.camera_fps}
              onChange={(e) => setForm({ ...form, camera_fps: Number(e.target.value) || 15 })}
            />
          </label>
        </div>

        <label style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 13 }}>
          <input
            type="checkbox"
            checked={form.retain_article_text}
            onChange={(e) => setForm({ ...form, retain_article_text: e.target.checked })}
          />
          <span>Retain extracted article text locally (off by default)</span>
        </label>

        <div style={{ display: "flex", alignItems: "center", gap: 12, marginTop: 6 }}>
          <button type="button" className="pill-btn-white" onClick={() => void handleSave()}>
            <span>Save Preferences</span>
          </button>
          {savedNotice && (
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: "var(--lime)" }}>
              <CheckCircle2 size={14} /> Saved
            </span>
          )}
        </div>
      </div>

      <div className="bento-card">
        <h3 style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>Privacy &amp; Data</h3>
        <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)", lineHeight: 1.6 }}>
          All computer vision, facial landmark extraction, calibration regression, and reading
          analytics run 100% locally on your Mac. Raw webcam frames are never persisted to disk or
          sent over the network.
        </p>
        <div style={{ marginTop: "auto" }}>
          <button
            type="button"
            className="pill-btn-dark"
            style={{ borderColor: "rgba(239, 68, 68, 0.4)", color: "#fca5a5" }}
            onClick={() => void onClearHistory()}
          >
            <Trash2 size={14} />
            <span>Delete All Reading History</span>
          </button>
        </div>
      </div>
    </div>
  );
}
