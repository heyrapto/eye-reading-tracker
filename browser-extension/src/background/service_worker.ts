import type {
  BackgroundToContentMessage,
  ContentToBackgroundMessage,
  PopupStatusResult,
  PopupToBackgroundMessage,
} from "../messaging/protocol";
import type {
  ActiveStateResponse,
  CalibrationStateResponse,
  CameraStatusResponse,
  CreateDocumentRequest,
  DocumentResponse,
  ExtractedArticleSummary,
  LiveTrackingResponse,
  SessionResponse,
  ViewportPayload,
} from "../shared/types";

const DEFAULT_API_BASE = "http://127.0.0.1:8765";
const STORAGE_KEYS = {
  token: "rt_api_token",
  apiBaseUrl: "rt_api_base_url",
} as const;

interface StoredAuth {
  token: string | null;
  apiBaseUrl: string;
}

const tabSummaries = new Map<number, ExtractedArticleSummary>();
const tabDocuments = new Map<number, DocumentResponse>();
const tabViewports = new Map<number, ViewportPayload>();
let activeSession: SessionResponse | null = null;
let activeTabId: number | null = null;

async function getStoredAuth(): Promise<StoredAuth> {
  const data = await chrome.storage.local.get([STORAGE_KEYS.token, STORAGE_KEYS.apiBaseUrl]);
  return {
    token: typeof data[STORAGE_KEYS.token] === "string" ? data[STORAGE_KEYS.token] : null,
    apiBaseUrl:
      typeof data[STORAGE_KEYS.apiBaseUrl] === "string" && data[STORAGE_KEYS.apiBaseUrl].length > 0
        ? data[STORAGE_KEYS.apiBaseUrl]
        : DEFAULT_API_BASE,
  };
}

function assertLoopbackUrl(rawUrl: string): string {
  const parsed = new URL(rawUrl);
  if (parsed.protocol !== "http:" || (parsed.hostname !== "127.0.0.1" && parsed.hostname !== "localhost")) {
    throw new Error("Local API URL must be http://127.0.0.1:<port> or http://localhost:<port>.");
  }
  return parsed.origin;
}

async function apiFetch<T>(
  path: string,
  options: { method?: string; body?: unknown; requireAuth?: boolean } = {},
): Promise<T> {
  const { token, apiBaseUrl } = await getStoredAuth();
  const base = assertLoopbackUrl(apiBaseUrl);
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "X-Request-ID": crypto.randomUUID(),
  };
  if (options.requireAuth !== false) {
    if (!token) {
      throw new Error("Extension is not paired with the Reading Tracker desktop app.");
    }
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${base}${path}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const errJson = (await response.json()) as { error?: { message?: string }; detail?: string };
      detail = errJson.error?.message ?? errJson.detail ?? detail;
    } catch {
      // ignore non-JSON error
    }
    if (response.status === 401) {
      await chrome.storage.local.remove(STORAGE_KEYS.token);
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

async function ensureContentScriptInjected(tabId: number): Promise<void> {
  await chrome.scripting.executeScript({
    target: { tabId },
    files: ["dist/content.js"],
  });
}

async function sendToContent<T>(tabId: number, message: BackgroundToContentMessage): Promise<T> {
  await ensureContentScriptInjected(tabId);
  return (await chrome.tabs.sendMessage(tabId, message)) as T;
}

async function ensureTabDocumentSynced(
  tabId: number,
  options: { forceRescan?: boolean; forceSync?: boolean } = {},
): Promise<{
  summary: ExtractedArticleSummary;
  viewport: ViewportPayload;
  document: DocumentResponse | null;
}> {
  const res = await sendToContent<{
    summary: ExtractedArticleSummary;
    viewport: ViewportPayload;
    payload?: CreateDocumentRequest | null;
  }>(tabId, {
    type: "EXTRACT_ARTICLE",
    forceRescan: Boolean(options.forceRescan),
    includePayload: true,
  });

  tabSummaries.set(tabId, res.summary);
  tabViewports.set(tabId, res.viewport);

  let doc = tabDocuments.get(tabId) ?? null;
  const { token } = await getStoredAuth();
  if (token && res.payload && (options.forceSync || doc === null || options.forceRescan)) {
    doc = await apiFetch<DocumentResponse>("/api/v1/documents", {
      method: "POST",
      body: res.payload,
    });
    tabDocuments.set(tabId, doc);
  }
  return { summary: res.summary, viewport: res.viewport, document: doc };
}

async function handlePopupMessage(msg: PopupToBackgroundMessage): Promise<unknown> {
  if (msg.type === "POPUP_PAIR") {
    const base = assertLoopbackUrl(msg.apiBaseUrl);
    await chrome.storage.local.set({ [STORAGE_KEYS.apiBaseUrl]: base });
    const res = await apiFetch<{ access_token: string }>("/api/v1/connection/pair", {
      method: "POST",
      requireAuth: false,
      body: {
        extension_id: chrome.runtime.id,
        pairing_code: msg.pairingCode.trim(),
        extension_version: chrome.runtime.getManifest().version,
      },
    });
    await chrome.storage.local.set({ [STORAGE_KEYS.token]: res.access_token });
    return { paired: true };
  }

  if (msg.type === "POPUP_DISCONNECT") {
    await chrome.storage.local.remove(STORAGE_KEYS.token);
    activeSession = null;
    return { paired: false };
  }

  if (msg.type === "POPUP_GET_STATUS") {
    const auth = await getStoredAuth();
    let apiReachable = false;
    let activeState: ActiveStateResponse | null = null;
    let errorMsg: string | undefined;

    try {
      await apiFetch("/health", { requireAuth: false });
      apiReachable = true;
      if (auth.token) {
        activeState = await apiFetch<ActiveStateResponse>("/api/v1/session/active");
        activeSession = activeState.session;
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "Desktop app unreachable";
    }

    // Probe article extraction and sync to backend if backend doesn't have an active document yet
    let extraction = tabSummaries.get(msg.tabId) ?? null;
    const needsBackendDoc = apiReachable && Boolean(auth.token) && activeState?.document === null;
    if (extraction === null || needsBackendDoc) {
      try {
        const synced = await ensureTabDocumentSynced(msg.tabId, {
          forceRescan: false,
          forceSync: needsBackendDoc,
        });
        extraction = synced.summary;
        if (needsBackendDoc && synced.document && activeState) {
          activeState = await apiFetch<ActiveStateResponse>("/api/v1/session/active");
        }
      } catch {
        // Ignore restricted pages such as chrome://
      }
    }

    const result: PopupStatusResult = {
      paired: Boolean((await getStoredAuth()).token),
      apiReachable,
      apiBaseUrl: auth.apiBaseUrl,
      activeState,
      extraction,
      document: tabDocuments.get(msg.tabId) ?? activeState?.document ?? null,
      session: activeSession ?? activeState?.session ?? null,
      error: errorMsg,
    };
    return result;
  }

  if (msg.type === "POPUP_DETECT_ARTICLE") {
    const synced = await ensureTabDocumentSynced(msg.tabId, {
      forceRescan: true,
      forceSync: true,
    });
    return synced.summary;
  }

  if (msg.type === "POPUP_MANUAL_SELECT") {
    await sendToContent(msg.tabId, { type: "ENTER_MANUAL_SELECTION" });
    return { ok: true };
  }

  if (msg.type === "POPUP_ENABLE_CAMERA") {
    return await apiFetch<CameraStatusResponse>("/api/v1/camera/start", { method: "POST" });
  }

  if (msg.type === "POPUP_STOP_CAMERA") {
    return await apiFetch<CameraStatusResponse>("/api/v1/camera/stop", { method: "POST" });
  }

  if (msg.type === "POPUP_OPEN_CAMERA_SETTINGS") {
    return await apiFetch<{ opened: boolean }>("/api/v1/camera/open-privacy-settings", {
      method: "POST",
    });
  }

  if (msg.type === "POPUP_START_CALIBRATION") {
    const synced = await ensureTabDocumentSynced(msg.tabId, {
      forceRescan: false,
      forceSync: true,
    });
    activeTabId = msg.tabId;

    const calState = await apiFetch<CalibrationStateResponse>("/api/v1/calibration/start", {
      method: "POST",
      body: { viewport: synced.viewport, include_validation_points: true },
    });
    await sendToContent(msg.tabId, {
      type: "START_CALIBRATION_OVERLAY",
      state: calState,
      autoStartSession: Boolean(msg.autoStartSession),
    });
    return calState;
  }

  if (msg.type === "POPUP_START_SESSION") {
    const synced = await ensureTabDocumentSynced(msg.tabId, {
      forceRescan: false,
      forceSync: true,
    });
    if (!synced.document) {
      throw new Error(
        synced.summary.message ??
          "No article detected on this page. Use 'Select Area' to pick the article text.",
      );
    }
    const session = await apiFetch<SessionResponse>("/api/v1/sessions", {
      method: "POST",
      body: { document_id: synced.document.document_id },
    });
    activeSession = session;
    activeTabId = msg.tabId;
    await sendToContent(msg.tabId, { type: "SET_ACTIVE_SESSION", sessionId: session.session_id });
    return session;
  }

  if (msg.type === "POPUP_SESSION_ACTION") {
    const session = await apiFetch<SessionResponse>(`/api/v1/sessions/${msg.sessionId}`, {
      method: "PATCH",
      body: { action: msg.action },
    });
    activeSession = msg.action === "stop" ? null : session;
    if (msg.action === "stop" && activeTabId !== null) {
      try {
        await sendToContent(activeTabId, { type: "SET_ACTIVE_SESSION", sessionId: null });
      } catch {
        // Tab may have navigated or closed
      }
      activeTabId = null;
    }
    return session;
  }

  return null;
}

async function handleContentMessage(
  msg: ContentToBackgroundMessage,
  tabId: number | undefined,
): Promise<unknown> {
  if (msg.type === "ARTICLE_EXTRACTED") {
    if (tabId !== undefined) {
      tabSummaries.set(tabId, msg.summary);
      tabViewports.set(tabId, msg.payload.viewport);
    }
    const { token } = await getStoredAuth();
    if (!token) {
      return { storedLocallyOnly: true };
    }
    const doc = await apiFetch<DocumentResponse>("/api/v1/documents", {
      method: "POST",
      body: msg.payload,
    });
    if (tabId !== undefined) {
      tabDocuments.set(tabId, doc);
    }
    return doc;
  }

  if (msg.type === "LAYOUT_UPDATED") {
    return await apiFetch("/api/v1/sessions/" + msg.sessionId + "/layout", {
      method: "POST",
      body: msg.payload,
    });
  }

  if (msg.type === "SESSION_EVENT") {
    return await apiFetch("/api/v1/sessions/" + msg.sessionId + "/events", {
      method: "POST",
      body: {
        event_type: msg.eventType,
        timestamp: performance.now() / 1000.0,
        viewport: msg.viewport ?? null,
        visible: msg.visible ?? null,
      },
    });
  }

  if (msg.type === "CALIBRATION_POLL_CAMERA") {
    return await apiFetch<CameraStatusResponse>("/api/v1/camera/status");
  }

  if (msg.type === "CALIBRATION_POLL_STATE") {
    return await apiFetch<CalibrationStateResponse>("/api/v1/calibration/state");
  }

  if (msg.type === "CALIBRATION_RESTART") {
    return await apiFetch<CalibrationStateResponse>("/api/v1/calibration/start", {
      method: "POST",
      body: { viewport: msg.viewport, include_validation_points: true },
    });
  }

  if (msg.type === "CALIBRATION_START_READING_AFTER" && tabId !== undefined) {
    const synced = await ensureTabDocumentSynced(tabId, {
      forceRescan: false,
      forceSync: true,
    });
    if (!synced.document) {
      throw new Error(
        synced.summary.message ??
          "No article detected on this page. Close this overlay and use 'Select Area' in the popup.",
      );
    }
    const session = await apiFetch<SessionResponse>("/api/v1/sessions", {
      method: "POST",
      body: { document_id: synced.document.document_id },
    });
    activeSession = session;
    activeTabId = tabId;
    await sendToContent(tabId, { type: "SET_ACTIVE_SESSION", sessionId: session.session_id });
    return session;
  }

  if (msg.type === "POLL_LIVE_TRACKING") {
    return await apiFetch<LiveTrackingResponse>(`/api/v1/sessions/${msg.sessionId}/live`);
  }

  if (msg.type === "CALIBRATION_STEP_POINT") {
    return await apiFetch<CalibrationStateResponse>("/api/v1/calibration/point", {
      method: "POST",
      body: { point_index: msg.pointIndex },
    });
  }

  if (msg.type === "CALIBRATION_FINISH") {
    return await apiFetch<CalibrationStateResponse>("/api/v1/calibration/finish", {
      method: "POST",
    });
  }

  if (msg.type === "CALIBRATION_CANCEL") {
    return await apiFetch<CalibrationStateResponse>("/api/v1/calibration/cancel", {
      method: "POST",
    });
  }

  return null;
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  const isPopup = typeof message?.type === "string" && message.type.startsWith("POPUP_");
  const promise = isPopup
    ? handlePopupMessage(message as PopupToBackgroundMessage)
    : handleContentMessage(message as ContentToBackgroundMessage, sender.tab?.id);

  promise
    .then((result) => sendResponse({ ok: true, data: result }))
    .catch((err: unknown) => {
      const msg = err instanceof Error ? err.message : "Unknown extension error";
      sendResponse({ ok: false, error: msg });
    });

  return true;
});
