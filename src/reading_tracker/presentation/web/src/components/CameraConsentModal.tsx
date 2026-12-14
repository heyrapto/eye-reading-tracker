import { Camera, Lock, ShieldAlert, X } from "lucide-react";
import type { CameraStatusResponse } from "../types";

interface CameraConsentModalProps {
  open: boolean;
  camera: CameraStatusResponse;
  busy: boolean;
  pendingLabel?: string;
  onAllowAndStart: () => void;
  onStopCamera: () => void;
  onOpenPrivacySettings: () => void;
  onClose: () => void;
}

export function CameraConsentModal({
  open,
  camera,
  busy,
  pendingLabel,
  onAllowAndStart,
  onStopCamera,
  onOpenPrivacySettings,
  onClose,
}: CameraConsentModalProps) {
  if (!open) return null;

  const isDenied =
    camera.os_permission_status === "denied" ||
    camera.os_permission_status === "restricted" ||
    camera.camera_state === "permission_denied";

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true">
      <div className="modal-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span className="card-icon-badge" style={{ width: 32, height: 32 }}>
              {isDenied ? <ShieldAlert size={16} color="#f87171" /> : <Camera size={16} color="#c4b5fd" />}
            </span>
            <strong style={{ fontSize: 16 }}>
              {camera.running
                ? "Local Camera Active"
                : isDenied
                  ? "macOS Camera Permission Blocked"
                  : "Enable Local Camera Tracking?"}
            </strong>
          </div>
          <button type="button" className="icon-circle-btn" onClick={onClose} aria-label="Close">
            <X size={15} />
          </button>
        </div>

        <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)", lineHeight: 1.55 }}>
          {camera.running
            ? "Your webcam is actively streaming eye landmarks in local RAM only. You can pause or stop camera access immediately at any time."
            : isDenied
              ? "macOS denied camera access for this process. Allow access under System Settings → Privacy & Security → Camera, then click Retry Camera."
              : "Reading Tracker uses your webcam exclusively on this Mac to extract facial and iris landmarks for gaze calibration and reading progression."}
        </p>

        <div
          style={{
            background: "#0b0b0e",
            border: "1px solid var(--border-subtle)",
            borderRadius: 12,
            padding: "10px 12px",
            display: "flex",
            alignItems: "center",
            gap: 10,
            fontSize: 12,
            color: "var(--text-secondary)",
          }}
        >
          <Lock size={14} color="#b5e642" />
          <span>100% local processing. No video frames are ever saved or transmitted.</span>
        </div>

        {camera.camera_error && (
          <div style={{ fontSize: 12, color: "#fca5a5", lineHeight: 1.4 }}>{camera.camera_error}</div>
        )}

        <div style={{ display: "flex", gap: 10, marginTop: 4 }}>
          {camera.running ? (
            <button type="button" className="pill-btn-dark" onClick={onStopCamera} disabled={busy}>
              Stop Camera
            </button>
          ) : (
            <button
              type="button"
              className="pill-btn-white"
              onClick={onAllowAndStart}
              disabled={busy}
            >
              {busy
                ? "Requesting Permission..."
                : isDenied
                  ? "Retry Camera"
                  : pendingLabel ?? "Allow Camera & Start"}
            </button>
          )}

          {isDenied && !camera.running && (
            <button type="button" className="pill-btn-dark" onClick={onOpenPrivacySettings}>
              Open Privacy Settings
            </button>
          )}

          <button type="button" className="pill-btn-dark" onClick={onClose}>
            {camera.running ? "Done" : "Not Now"}
          </button>
        </div>
      </div>
    </div>
  );
}
