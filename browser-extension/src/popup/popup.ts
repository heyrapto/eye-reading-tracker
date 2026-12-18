import type { PopupStatusResult, PopupToBackgroundMessage } from "../messaging/protocol";

const connBadge = document.getElementById("conn-badge") as HTMLSpanElement;
const pairSection = document.getElementById("pair-section") as HTMLElement;
const mainSection = document.getElementById("main-section") as HTMLElement;
const apiUrlInput = document.getElementById("api-url-input") as HTMLInputElement;
const pairingCodeInput = document.getElementById("pairing-code-input") as HTMLInputElement;
const pairBtn = document.getElementById("pair-btn") as HTMLButtonElement;
const cameraStatusEl = document.getElementById("camera-status") as HTMLSpanElement;
const trackingStatusEl = document.getElementById("tracking-status") as HTMLSpanElement;
const calibrationStatusEl = document.getElementById("calibration-status") as HTMLSpanElement;
const extractionStatusEl = document.getElementById("extraction-status") as HTMLSpanElement;
const articleTitleEl = document.getElementById("article-title") as HTMLDivElement;
const articleMetaEl = document.getElementById("article-meta") as HTMLDivElement;
const cameraConsentCard = document.getElementById("camera-consent-card") as HTMLDivElement;
const cameraConsentTitle = document.getElementById("camera-consent-title") as HTMLParagraphElement;
const cameraConsentCopy = document.getElementById("camera-consent-copy") as HTMLParagraphElement;
const allowCameraBtn = document.getElementById("allow-camera-btn") as HTMLButtonElement;
const openCamSettingsBtn = document.getElementById("open-cam-settings-btn") as HTMLButtonElement;
const cancelConsentBtn = document.getElementById("cancel-consent-btn") as HTMLButtonElement;
const cameraToggleBtn = document.getElementById("camera-toggle-btn") as HTMLButtonElement;
const rescanBtn = document.getElementById("rescan-btn") as HTMLButtonElement;
const manualSelectBtn = document.getElementById("manual-select-btn") as HTMLButtonElement;
const calibrateBtn = document.getElementById("calibrate-btn") as HTMLButtonElement;
const startBtn = document.getElementById("start-btn") as HTMLButtonElement;
const activeControls = document.getElementById("active-controls") as HTMLDivElement;
const pauseBtn = document.getElementById("pause-btn") as HTMLButtonElement;
const resumeBtn = document.getElementById("resume-btn") as HTMLButtonElement;
const stopBtn = document.getElementById("stop-btn") as HTMLButtonElement;
const disconnectBtn = document.getElementById("disconnect-btn") as HTMLButtonElement;
const errorBanner = document.getElementById("error-banner") as HTMLParagraphElement;

let currentTabId = -1;
let currentSessionId: string | null = null;
let lastStatus: PopupStatusResult | null = null;
let pendingAfterCamera: "calibrate" | "start" | null = null;

async function sendPopupMsg<T>(msg: PopupToBackgroundMessage): Promise<T> {
  const res = (await chrome.runtime.sendMessage(msg)) as {
    ok: boolean;
    data?: T;
    error?: string;
  };
  if (!res.ok) {
    throw new Error(res.error ?? "Background worker error");
  }
  return res.data as T;
}

function showError(message: string | null): void {
  if (!message) {
    errorBanner.textContent = "";
    errorBanner.classList.add("hidden");
    return;
  }
  errorBanner.textContent = message;
  errorBanner.classList.remove("hidden");
}

function showCameraConsentPrompt(
  action: "calibrate" | "start" | null,
  osPermStatus: string,
): void {
  pendingAfterCamera = action;
  cameraConsentCard.classList.remove("hidden");
  if (osPermStatus === "denied" || osPermStatus === "restricted") {
    cameraConsentTitle.textContent = "macOS Camera Permission Blocked";
    cameraConsentCopy.textContent =
      "Camera access was denied in macOS Privacy settings. Open System Settings to allow camera access for Reading Tracker, then retry.";
    openCamSettingsBtn.classList.remove("hidden");
    allowCameraBtn.textContent = "Retry Camera";
  } else {
    cameraConsentTitle.textContent = "Enable Local Camera Tracking?";
    cameraConsentCopy.textContent =
      "Reading Tracker needs temporary camera access to calibrate and track eye movements. Processing stays 100% on your Mac and no footage is saved.";
    openCamSettingsBtn.classList.add("hidden");
    allowCameraBtn.textContent = action ? "Allow Camera & Continue" : "Allow Camera";
  }
}

function hideCameraConsentPrompt(): void {
  pendingAfterCamera = null;
  cameraConsentCard.classList.add("hidden");
}

function renderStatus(status: PopupStatusResult): void {
  lastStatus = status;
  apiUrlInput.value = status.apiBaseUrl;

  if (!status.paired) {
    connBadge.textContent = "Unpaired";
    connBadge.className = "badge badge-muted";
    pairSection.classList.remove("hidden");
    mainSection.classList.add("hidden");
    showError(status.error ?? null);
    return;
  }

  pairSection.classList.add("hidden");
  mainSection.classList.remove("hidden");

  if (status.apiReachable) {
    connBadge.textContent = "Connected";
    connBadge.className = "badge badge-ok";
  } else {
    connBadge.textContent = "App Offline";
    connBadge.className = "badge badge-warn";
  }

  const activeState = status.activeState;
  const camRunning = activeState?.camera_state === "running";
  const osPerm = activeState?.os_permission_status ?? "not_determined";

  cameraStatusEl.textContent = camRunning
    ? "Active (Local)"
    : osPerm === "denied"
      ? "Permission Denied"
      : osPerm === "not_determined"
        ? "Permission Needed"
        : "Stopped";
  cameraToggleBtn.textContent = camRunning ? "Stop Camera" : "Enable Camera";
  cameraToggleBtn.disabled = !status.apiReachable;

  trackingStatusEl.textContent = activeState
    ? activeState.tracking_status.replaceAll("_", " ")
    : "Unavailable";
  calibrationStatusEl.textContent = activeState?.calibrated ? "Calibrated" : "Needs Calibration";

  const ext = status.extraction;
  const doc = status.document;
  if (ext && ext.status === "detected") {
    extractionStatusEl.textContent = `Ready (${ext.strategy})`;
    articleTitleEl.textContent = ext.title;
    articleMetaEl.textContent = `${ext.wordCount.toLocaleString()} words • ${ext.paragraphCount} paragraphs`;
  } else if (doc) {
    extractionStatusEl.textContent = "Synced";
    articleTitleEl.textContent = doc.title;
    articleMetaEl.textContent = `${doc.word_count.toLocaleString()} words`;
  } else if (ext && ext.status === "manual_required") {
    extractionStatusEl.textContent = "Manual selection needed";
    articleTitleEl.textContent = ext.title || "No article container found";
    articleMetaEl.textContent = ext.message ?? "Click 'Select Area' on the page";
  } else {
    extractionStatusEl.textContent = "No article";
    articleTitleEl.textContent = "Open an article webpage to track";
    articleMetaEl.textContent = "0 words";
  }

  const sess = status.session;
  currentSessionId = sess && (sess.status === "active" || sess.status === "paused") ? sess.session_id : null;
  if (currentSessionId && sess) {
    startBtn.classList.add("hidden");
    activeControls.classList.remove("hidden");
    if (sess.status === "paused") {
      pauseBtn.classList.add("hidden");
      resumeBtn.classList.remove("hidden");
    } else {
      pauseBtn.classList.remove("hidden");
      resumeBtn.classList.add("hidden");
    }
  } else {
    startBtn.classList.remove("hidden");
    activeControls.classList.add("hidden");
    startBtn.disabled = !status.apiReachable || !(ext?.status === "detected" || doc !== null);
  }

  calibrateBtn.disabled = !status.apiReachable;
  showError(status.error ?? null);
}

async function refresh(): Promise<void> {
  if (currentTabId < 0) {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    currentTabId = tab?.id ?? -1;
  }
  if (currentTabId < 0) {
    showError("No active browser tab found.");
    return;
  }
  try {
    const status = await sendPopupMsg<PopupStatusResult>({
      type: "POPUP_GET_STATUS",
      tabId: currentTabId,
    });
    renderStatus(status);
  } catch (err) {
    showError(err instanceof Error ? err.message : "Failed to inspect tab");
  }
}

async function proceedCalibration(autoStartSession = false): Promise<void> {
  await sendPopupMsg({
    type: "POPUP_START_CALIBRATION",
    tabId: currentTabId,
    autoStartSession,
  });
  window.close();
}

async function proceedStartSession(): Promise<void> {
  // Always refresh live calibration state before deciding whether to run calibration
  const latest = await sendPopupMsg<PopupStatusResult>({
    type: "POPUP_GET_STATUS",
    tabId: currentTabId,
  });
  renderStatus(latest);

  if (!latest.activeState?.calibrated) {
    await proceedCalibration(true);
    return;
  }
  await sendPopupMsg({ type: "POPUP_START_SESSION", tabId: currentTabId });
  await refresh();
}

pairBtn.addEventListener("click", async () => {
  showError(null);
  try {
    await sendPopupMsg({
      type: "POPUP_PAIR",
      pairingCode: pairingCodeInput.value,
      apiBaseUrl: apiUrlInput.value,
    });
    await refresh();
  } catch (err) {
    showError(err instanceof Error ? err.message : "Pairing failed");
  }
});

disconnectBtn.addEventListener("click", async () => {
  await sendPopupMsg({ type: "POPUP_DISCONNECT" });
  await refresh();
});

rescanBtn.addEventListener("click", async () => {
  showError(null);
  try {
    await sendPopupMsg({ type: "POPUP_DETECT_ARTICLE", tabId: currentTabId });
    await refresh();
  } catch (err) {
    showError(err instanceof Error ? err.message : "Detection failed");
  }
});

manualSelectBtn.addEventListener("click", async () => {
  showError(null);
  try {
    await sendPopupMsg({ type: "POPUP_MANUAL_SELECT", tabId: currentTabId });
    window.close();
  } catch (err) {
    showError(err instanceof Error ? err.message : "Manual selection failed");
  }
});

cameraToggleBtn.addEventListener("click", async () => {
  showError(null);
  const running = lastStatus?.activeState?.camera_state === "running";
  try {
    if (running) {
      await sendPopupMsg({ type: "POPUP_STOP_CAMERA" });
      hideCameraConsentPrompt();
    } else {
      await sendPopupMsg({ type: "POPUP_ENABLE_CAMERA" });
    }
    await refresh();
  } catch (err) {
    showError(err instanceof Error ? err.message : "Camera toggle failed");
    await refresh();
  }
});

calibrateBtn.addEventListener("click", async () => {
  showError(null);
  const running = lastStatus?.activeState?.camera_state === "running";
  if (!running) {
    showCameraConsentPrompt("calibrate", lastStatus?.activeState?.os_permission_status ?? "not_determined");
    return;
  }
  try {
    await proceedCalibration();
  } catch (err) {
    showError(err instanceof Error ? err.message : "Calibration start failed");
  }
});

startBtn.addEventListener("click", async () => {
  showError(null);
  const running = lastStatus?.activeState?.camera_state === "running";
  if (!running) {
    showCameraConsentPrompt("start", lastStatus?.activeState?.os_permission_status ?? "not_determined");
    return;
  }
  startBtn.disabled = true;
  startBtn.textContent = "Starting...";
  try {
    await proceedStartSession();
  } catch (err) {
    showError(err instanceof Error ? err.message : "Failed to start session");
  } finally {
    startBtn.textContent = "Start Reading";
    startBtn.disabled = false;
  }
});

allowCameraBtn.addEventListener("click", async () => {
  showError(null);
  allowCameraBtn.disabled = true;
  try {
    await sendPopupMsg({ type: "POPUP_ENABLE_CAMERA" });
    const nextAction = pendingAfterCamera;
    hideCameraConsentPrompt();
    if (nextAction === "calibrate") {
      await proceedCalibration();
    } else if (nextAction === "start") {
      await proceedStartSession();
    } else {
      await refresh();
    }
  } catch (err) {
    showError(err instanceof Error ? err.message : "Camera permission or startup failed");
    await refresh();
    showCameraConsentPrompt(pendingAfterCamera, lastStatus?.activeState?.os_permission_status ?? "denied");
  } finally {
    allowCameraBtn.disabled = false;
  }
});

openCamSettingsBtn.addEventListener("click", async () => {
  await sendPopupMsg({ type: "POPUP_OPEN_CAMERA_SETTINGS" });
});

cancelConsentBtn.addEventListener("click", () => {
  hideCameraConsentPrompt();
});

pauseBtn.addEventListener("click", async () => {
  if (!currentSessionId) return;
  await sendPopupMsg({ type: "POPUP_SESSION_ACTION", sessionId: currentSessionId, action: "pause" });
  await refresh();
});

resumeBtn.addEventListener("click", async () => {
  if (!currentSessionId) return;
  await sendPopupMsg({ type: "POPUP_SESSION_ACTION", sessionId: currentSessionId, action: "resume" });
  await refresh();
});

stopBtn.addEventListener("click", async () => {
  if (!currentSessionId) return;
  await sendPopupMsg({ type: "POPUP_SESSION_ACTION", sessionId: currentSessionId, action: "stop" });
  await refresh();
});

void refresh();
