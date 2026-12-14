import { useCallback, useEffect, useRef, useState } from "react";
import { api, initTokenFromLocation } from "./api";
import { CameraConsentModal } from "./components/CameraConsentModal";
import { DashboardTab } from "./components/DashboardTab";
import {
  ActiveSessionTab,
  ArticleTab,
  CalibrationTab,
  ReportsTab,
  SettingsTab,
} from "./components/SecondaryTabs";
import { TopNav } from "./components/TopNav";
import type { NavTab, ReadingReport, SettingsData, UiOverview } from "./types";

export function App() {
  const [activeTab, setActiveTab] = useState<NavTab>("dashboard");
  const [overview, setOverview] = useState<UiOverview | null>(null);
  const [selectedReport, setSelectedReport] = useState<ReadingReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cameraModalOpen, setCameraModalOpen] = useState(false);
  const [cameraBusy, setCameraBusy] = useState(false);
  const [pendingAction, setPendingAction] = useState<"start_session" | "calibration" | null>(null);
  const lastAutoPromptDocIdRef = useRef<string | null>(null);

  const refreshOverview = useCallback(async () => {
    try {
      const data = await api.getOverview();
      setOverview(data);
      // Prompt once when a new article arrives while the camera is still off
      if (
        data.document &&
        !data.camera.running &&
        lastAutoPromptDocIdRef.current !== data.document.document_id
      ) {
        lastAutoPromptDocIdRef.current = data.document.document_id;
        setPendingAction(null);
        setCameraModalOpen(true);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to reach Reading Tracker API");
    }
  }, []);

  useEffect(() => {
    initTokenFromLocation();
    void refreshOverview();
    const timer = window.setInterval(() => {
      void refreshOverview();
    }, 500);
    return () => window.clearInterval(timer);
  }, [refreshOverview]);

  const handleAllowCamera = async () => {
    setCameraBusy(true);
    setError(null);
    try {
      await api.startCamera();
      await refreshOverview();
      setCameraModalOpen(false);
      if (pendingAction === "start_session" && overview?.document) {
        await api.startSession(overview.document.document_id);
        setActiveTab("session");
      } else if (pendingAction === "calibration") {
        setActiveTab("calibration");
      }
      setPendingAction(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Camera startup failed");
      await refreshOverview();
    } finally {
      setCameraBusy(false);
    }
  };

  const handleStopCamera = async () => {
    setCameraBusy(true);
    try {
      await api.stopCamera();
      await refreshOverview();
      setCameraModalOpen(false);
    } finally {
      setCameraBusy(false);
    }
  };

  const handleStartReading = async () => {
    if (!overview) return;
    if (overview.session && (overview.session.status === "active" || overview.session.status === "paused")) {
      setActiveTab("session");
      return;
    }
    if (!overview.camera.running) {
      setPendingAction("start_session");
      setCameraModalOpen(true);
      return;
    }
    try {
      await api.startSession(overview.document?.document_id);
      setActiveTab("session");
      await refreshOverview();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start session");
    }
  };

  const handleOpenCalibration = () => {
    if (overview && !overview.camera.running) {
      setPendingAction("calibration");
      setCameraModalOpen(true);
      return;
    }
    setActiveTab("calibration");
  };

  const handleTogglePause = async () => {
    if (!overview?.session) return;
    const action = overview.session.status === "paused" ? "resume" : "pause";
    await api.patchSession(overview.session.session_id, action);
    await refreshOverview();
  };

  const handleStopSession = async () => {
    if (!overview?.session) return;
    const sessId = overview.session.session_id;
    await api.patchSession(sessId, "stop");
    const rep = await api.getReport(sessId);
    setSelectedReport(rep);
    setActiveTab("reports");
    await refreshOverview();
  };

  const handleSelectReport = async (sessionId: string) => {
    try {
      const rep = await api.getReport(sessionId);
      setSelectedReport(rep);
      setActiveTab("reports");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load report");
    }
  };

  const handleDeleteSession = async (sessionId: string) => {
    await api.deleteSession(sessionId);
    if (selectedReport?.session_id === sessionId) {
      setSelectedReport(null);
    }
    await refreshOverview();
  };

  const handleSaveSettings = async (data: SettingsData) => {
    await api.saveSettings(data);
    await refreshOverview();
  };

  const handleClearHistory = async () => {
    await api.clearHistory();
    setSelectedReport(null);
    await refreshOverview();
  };

  if (!overview) {
    return (
      <div className="app-shell">
        <div className="bento-card" style={{ marginTop: 40, padding: 32 }}>
          <div className="brand-group">
            <span className="brand-orb" />
            <span className="brand-title">Reading Tracker</span>
          </div>
          <p style={{ color: "var(--text-secondary)", fontSize: 13 }}>
            {error ?? "Connecting to local Reading Tracker engine..."}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <TopNav
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        overview={overview}
        onOpenCameraPrompt={() => {
          setPendingAction(null);
          setCameraModalOpen(true);
        }}
        onRotatePairingCode={() => void api.rotatePairingCode().then(refreshOverview)}
      />

      {error && (
        <div className="error-toast">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => setError(null)}
            style={{ background: "none", border: "none", color: "#fff", cursor: "pointer" }}
          >
            Dismiss
          </button>
        </div>
      )}

      {activeTab === "dashboard" && (
        <DashboardTab
          overview={overview}
          onStartReading={() => void handleStartReading()}
          onOpenCalibration={handleOpenCalibration}
          onOpenCameraPrompt={() => {
            setPendingAction(null);
            setCameraModalOpen(true);
          }}
          onSelectSessionReport={(id) => void handleSelectReport(id)}
          onDeleteSession={(id) => void handleDeleteSession(id)}
          onNavigateTab={setActiveTab}
        />
      )}

      {activeTab === "article" && (
        <ArticleTab
          overview={overview}
          onStartReading={() => void handleStartReading()}
          onOpenCalibration={handleOpenCalibration}
        />
      )}

      {activeTab === "calibration" && (
        <CalibrationTab
          overview={overview}
          onOpenCameraPrompt={() => {
            setPendingAction(null);
            setCameraModalOpen(true);
          }}
          onClearCalibration={() => void api.clearCalibration().then(refreshOverview)}
          onTogglePreview={(enabled) => void api.setPreviewEnabled(enabled).then(refreshOverview)}
        />
      )}

      {activeTab === "session" && (
        <ActiveSessionTab
          overview={overview}
          onTogglePause={() => void handleTogglePause()}
          onStopSession={() => void handleStopSession()}
          onStartReading={() => void handleStartReading()}
        />
      )}

      {activeTab === "reports" && (
        <ReportsTab
          report={selectedReport}
          overview={overview}
          onSelectSession={(id) => void handleSelectReport(id)}
        />
      )}

      {activeTab === "settings" && (
        <SettingsTab
          overview={overview}
          onSaveSettings={handleSaveSettings}
          onClearHistory={handleClearHistory}
        />
      )}

      <CameraConsentModal
        open={cameraModalOpen}
        camera={overview.camera}
        busy={cameraBusy}
        pendingLabel={
          pendingAction === "start_session"
            ? "Allow Camera & Start Reading"
            : pendingAction === "calibration"
              ? "Allow Camera & Calibrate"
              : undefined
        }
        onAllowAndStart={() => void handleAllowCamera()}
        onStopCamera={() => void handleStopCamera()}
        onOpenPrivacySettings={() => void api.openPrivacySettings()}
        onClose={() => {
          setPendingAction(null);
          setCameraModalOpen(false);
        }}
      />
    </div>
  );
}

export default App;
