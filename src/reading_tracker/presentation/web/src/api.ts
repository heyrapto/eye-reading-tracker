import type {
  CameraStatusResponse,
  ReadingReport,
  SessionResponse,
  SettingsData,
  UiOverview,
} from "./types";

let authToken: string | null = null;

export function initTokenFromLocation(): string | null {
  const hash = window.location.hash;
  if (hash.includes("token=")) {
    const params = new URLSearchParams(hash.slice(1));
    const tok = params.get("token");
    if (tok) {
      authToken = tok;
      sessionStorage.setItem("rt_ui_token", tok);
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
      return tok;
    }
  }
  const stored = sessionStorage.getItem("rt_ui_token");
  if (stored) {
    authToken = stored;
  }
  return authToken;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!authToken) {
    initTokenFromLocation();
  }
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }

  const res = await fetch(path, { ...init, headers });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = (await res.json()) as { error?: { message?: string }; detail?: string };
      msg = data.error?.message ?? data.detail ?? msg;
    } catch {
      // ignore parse error
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export const api = {
  getOverview: () => request<UiOverview>("/api/v1/ui/overview"),
  rotatePairingCode: () => request<{ pairing_code: string }>("/api/v1/ui/pairing/rotate", { method: "POST" }),
  startCamera: () => request<CameraStatusResponse>("/api/v1/camera/start", { method: "POST" }),
  stopCamera: () => request<CameraStatusResponse>("/api/v1/camera/stop", { method: "POST" }),
  openPrivacySettings: () =>
    request<{ opened: boolean }>("/api/v1/camera/open-privacy-settings", { method: "POST" }),
  setPreviewEnabled: (enabled: boolean) =>
    request<CameraStatusResponse>("/api/v1/camera/preview", {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),
  getPreviewFrame: () =>
    request<{ available: boolean; image_data_url: string | null }>("/api/v1/camera/preview-frame"),
  startSession: (documentId?: string) =>
    request<SessionResponse>("/api/v1/sessions", {
      method: "POST",
      body: JSON.stringify({ document_id: documentId ?? null }),
    }),
  patchSession: (sessionId: string, action: "pause" | "resume" | "stop" | "abort") =>
    request<SessionResponse>(`/api/v1/sessions/${sessionId}`, {
      method: "PATCH",
      body: JSON.stringify({ action }),
    }),
  getReport: (sessionId: string) => request<ReadingReport>(`/api/v1/sessions/${sessionId}/report`),
  deleteSession: (sessionId: string) =>
    request<{ deleted: boolean }>(`/api/v1/sessions/${sessionId}`, { method: "DELETE" }),
  clearHistory: () => request<{ deleted_count: number }>("/api/v1/history", { method: "DELETE" }),
  clearCalibration: () =>
    request<{ deleted_count: number }>("/api/v1/calibration", { method: "DELETE" }),
  saveSettings: (settings: SettingsData) =>
    request<SettingsData>("/api/v1/settings", {
      method: "PUT",
      body: JSON.stringify(settings),
    }),
};
