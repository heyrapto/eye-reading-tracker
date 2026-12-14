export interface ViewportPayload {
  width: number;
  height: number;
  device_pixel_ratio: number;
  zoom_level: number;
  scroll_x: number;
  scroll_y: number;
  viewport_id: string;
}

export interface ParagraphPayload {
  paragraph_index: number;
  text: string;
  starting_word_index: number;
  ending_word_index: number;
}

export interface WordPayload {
  word_index: number;
  paragraph_index: number;
  text: string;
  start_offset: number;
  end_offset: number;
}

export interface CreateDocumentRequest {
  title: string;
  url: string;
  paragraphs: ParagraphPayload[];
  words: WordPayload[];
  viewport: ViewportPayload;
}

export interface DocumentResponse {
  document_id: string;
  title: string;
  url: string;
  word_count: number;
  paragraph_count: number;
  sentence_count: number;
  estimated_reading_seconds: number;
  reading_speed_wpm: number;
  average_sentence_length: number;
  complexity_score: number;
  extracted_at: string;
}

export interface WordGeometryPayload {
  word_index: number;
  paragraph_index: number;
  line_index: number;
  x: number;
  y: number;
  width: number;
  height: number;
  viewport_id: string;
  timestamp: number;
}

export interface LayoutUpdateRequest {
  viewport: ViewportPayload;
  words: WordGeometryPayload[];
}

export interface SessionResponse {
  session_id: string;
  document_id: string;
  status: string;
  started_at: string;
  ended_at: string | null;
  active_duration: number;
  total_duration: number;
  current_reading_speed: number;
  estimated_coverage: number;
  tracking_quality: string;
  tracking_status: string;
  calibrated: boolean;
}

export interface CalibrationTargetSchema {
  point_index: number;
  norm_x: number;
  norm_y: number;
  target_x: number;
  target_y: number;
  is_validation: boolean;
}

export interface CalibrationStateResponse {
  active: boolean;
  current_point_index: number;
  collected_valid_samples: number;
  required_samples_per_point: number;
  rejected_samples: number;
  point_ready: boolean;
  live_issue: string | null;
  error_message: string | null;
  targets: CalibrationTargetSchema[];
  calibrated: boolean;
  calibration_quality: string | null;
  calibration_confidence: number | null;
  mean_error_px: number | null;
}

export interface ActiveStateResponse {
  extension_connected: boolean;
  camera_state: string;
  os_permission_status: string;
  calibrated: boolean;
  tracking_status: string;
  document: DocumentResponse | null;
  session: SessionResponse | null;
  calibration_active: boolean;
}

export interface CameraStatusResponse {
  camera_state: string;
  camera_error: string | null;
  os_permission_status: string;
  running: boolean;
  preview_enabled: boolean;
  face_detected: boolean;
  face_count: number;
  blink_detected: boolean;
  eye_visibility: number;
  lighting_score: number;
}

export interface LiveTrackingResponse {
  session_id: string;
  status: string;
  tracking_status: string;
  calibrated: boolean;
  current_word_index: number | null;
  current_paragraph_index: number | null;
  gaze_x: number | null;
  gaze_y: number | null;
  gaze_valid: boolean;
  estimated_coverage: number;
  current_reading_speed: number;
}

export type ExtractionStatus = "idle" | "detected" | "manual_required" | "error";

export interface ExtractedArticleSummary {
  status: ExtractionStatus;
  strategy: "article" | "main" | "manual" | "scored_container" | "none";
  title: string;
  url: string;
  wordCount: number;
  paragraphCount: number;
  message?: string;
}
