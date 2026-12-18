import type {
  ActiveStateResponse,
  CalibrationStateResponse,
  CameraStatusResponse,
  CreateDocumentRequest,
  DocumentResponse,
  ExtractedArticleSummary,
  LayoutUpdateRequest,
  LiveTrackingResponse,
  SessionResponse,
  ViewportPayload,
} from "../shared/types";

export type ContentToBackgroundMessage =
  | { type: "ARTICLE_EXTRACTED"; payload: CreateDocumentRequest; summary: ExtractedArticleSummary }
  | { type: "LAYOUT_UPDATED"; sessionId: string; payload: LayoutUpdateRequest }
  | {
      type: "SESSION_EVENT";
      sessionId: string;
      eventType: "scroll" | "resize" | "zoom" | "visibility_change" | "manual_selection" | "heartbeat";
      viewport?: ViewportPayload;
      visible?: boolean;
    }
  | { type: "CALIBRATION_POLL_CAMERA" }
  | { type: "CALIBRATION_POLL_STATE" }
  | { type: "CALIBRATION_RESTART"; viewport: ViewportPayload }
  | { type: "CALIBRATION_STEP_POINT"; pointIndex: number }
  | { type: "CALIBRATION_FINISH" }
  | { type: "CALIBRATION_CANCEL" }
  | { type: "CALIBRATION_START_READING_AFTER" }
  | { type: "POLL_LIVE_TRACKING"; sessionId: string };

export type BackgroundToContentMessage =
  | { type: "EXTRACT_ARTICLE"; forceRescan?: boolean; includePayload?: boolean }
  | { type: "ENTER_MANUAL_SELECTION" }
  | { type: "SET_ACTIVE_SESSION"; sessionId: string | null }
  | { type: "REQUEST_LAYOUT_SNAPSHOT"; sessionId: string }
  | { type: "START_CALIBRATION_OVERLAY"; state: CalibrationStateResponse; autoStartSession?: boolean }
  | { type: "STOP_CALIBRATION_OVERLAY" };

export type PopupToBackgroundMessage =
  | { type: "POPUP_GET_STATUS"; tabId: number }
  | { type: "POPUP_PAIR"; pairingCode: string; apiBaseUrl: string }
  | { type: "POPUP_DISCONNECT" }
  | { type: "POPUP_DETECT_ARTICLE"; tabId: number }
  | { type: "POPUP_MANUAL_SELECT"; tabId: number }
  | { type: "POPUP_START_CALIBRATION"; tabId: number; autoStartSession?: boolean }
  | { type: "POPUP_START_SESSION"; tabId: number }
  | { type: "POPUP_ENABLE_CAMERA" }
  | { type: "POPUP_STOP_CAMERA" }
  | { type: "POPUP_OPEN_CAMERA_SETTINGS" }
  | { type: "POPUP_SESSION_ACTION"; sessionId: string; action: "pause" | "resume" | "stop" };

export interface PopupStatusResult {
  paired: boolean;
  apiReachable: boolean;
  apiBaseUrl: string;
  activeState: ActiveStateResponse | null;
  extraction: ExtractedArticleSummary | null;
  document: DocumentResponse | null;
  session: SessionResponse | null;
  error?: string;
}
