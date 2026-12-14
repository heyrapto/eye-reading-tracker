import { useState } from "react";
import { Camera, Link2, RefreshCw, ShieldCheck } from "lucide-react";
import type { NavTab, UiOverview } from "../types";

interface TopNavProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  overview: UiOverview;
  onOpenCameraPrompt: () => void;
  onRotatePairingCode: () => void;
}

const TABS: Array<{ id: NavTab; label: string }> = [
  { id: "dashboard", label: "Dashboard" },
  { id: "article", label: "Article" },
  { id: "calibration", label: "Calibration" },
  { id: "session", label: "Session" },
  { id: "reports", label: "Reports" },
  { id: "settings", label: "Settings" },
];

export function TopNav({
  activeTab,
  onSelectTab,
  overview,
  onOpenCameraPrompt,
  onRotatePairingCode,
}: TopNavProps) {
  const [pairingOpen, setPairingOpen] = useState(false);

  const camRunning = overview.camera.running;
  const camDenied =
    overview.camera.os_permission_status === "denied" ||
    overview.camera.os_permission_status === "restricted";

  return (
    <header className="topbar">
      <div className="brand-group">
        <span className="brand-orb" aria-hidden="true" />
        <span className="brand-title">Reading Tracker</span>
      </div>

      <nav className="nav-pills" aria-label="Primary">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`nav-pill ${activeTab === t.id ? "active" : ""}`}
            onClick={() => onSelectTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </nav>

      <div className="topbar-actions">
        <button
          type="button"
          className="camera-status-pill"
          onClick={onOpenCameraPrompt}
          title="Manage local camera consent and permission"
        >
          <span
            className="inline-dot"
            style={{
              background: camRunning
                ? "var(--lime)"
                : camDenied
                  ? "var(--danger)"
                  : "#f59e0b",
            }}
          />
          <Camera size={14} />
          <span>
            {camRunning
              ? "Camera Active"
              : camDenied
                ? "Camera Blocked"
                : "Enable Camera"}
          </span>
        </button>

        <button
          type="button"
          className="icon-circle-btn"
          onClick={() => setPairingOpen((v) => !v)}
          title="Chrome Extension Pairing & Connection"
          aria-label="Chrome Extension Pairing"
        >
          <Link2 size={16} />
          <span
            className={`status-dot ${overview.extension_connected ? "dot-lime" : "dot-violet"}`}
          />
        </button>

        <button
          type="button"
          className="icon-circle-btn"
          onClick={() => onSelectTab("calibration")}
          title={overview.calibrated ? "Calibrated" : "Needs calibration"}
          aria-label="Calibration status"
        >
          <ShieldCheck size={16} />
          <span
            className={`status-dot ${overview.calibrated ? "dot-lime" : "dot-amber"}`}
          />
        </button>

        {pairingOpen && (
          <div className="popover-card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong style={{ fontSize: 13 }}>Chrome Extension Pairing</strong>
              <span
                style={{
                  fontSize: 11,
                  color: overview.extension_connected ? "var(--lime)" : "var(--text-secondary)",
                }}
              >
                {overview.extension_connected ? "Connected" : "Waiting"}
              </span>
            </div>
            <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
              API: <code style={{ color: "#fff" }}>{overview.api_base_url}</code>
            </div>
            <div
              style={{
                background: "#0b0b0e",
                border: "1px solid var(--border-subtle)",
                borderRadius: 12,
                padding: "10px 12px",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
              }}
            >
              <div>
                <div style={{ fontSize: 11, color: "var(--text-secondary)" }}>Pairing Code</div>
                <div style={{ fontSize: 20, fontWeight: 700, letterSpacing: "0.14em" }}>
                  {overview.pairing_code}
                </div>
              </div>
              <button
                type="button"
                className="icon-circle-btn"
                onClick={onRotatePairingCode}
                title="Generate new pairing code"
              >
                <RefreshCw size={14} />
              </button>
            </div>
            <div style={{ fontSize: 11, color: "var(--text-secondary)", lineHeight: 1.45 }}>
              Enter this code in the Chrome Extension popup to connect securely over loopback.
            </div>
          </div>
        )}
      </div>
    </header>
  );
}
