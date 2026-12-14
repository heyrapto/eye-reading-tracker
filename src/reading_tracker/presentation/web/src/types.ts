export interface ViewportPayload {
  width: number;
  height: number;
  device_pixel_ratio: number;
  zoom_level: number;
  scroll_x: number;
  scroll_y: number;
  viewport_id: string;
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

export interface CalibrationSummary {
  calibration_id: string;
  quality: string;
  confidence: number;
  mean_error_px: number;
  median_error_px: number;
  p90_error_px: number;
  validation_sample_count: number;
  calibrated_at: string;
}

export interface ParagraphSummary {
  paragraph_index: number;
  status: string;
  coverage_percentage: number;
  revisit_count: number;
}

export interface PreviewWord {
  word_index: number;
  paragraph_index: number;
  text: string;
  covered: boolean;
  is_current: boolean;
}

export interface LiveProgress {
  covered_words: number;
  total_words: number;
  covered_lines: number;
  total_lines: number;
  covered_paragraphs: number;
  total_paragraphs: number;
  current_word_index: number | null;
  current_paragraph_index: number | null;
  skipped_candidates: number[];
  revisit_count: number;
  away_duration_seconds: number;
  overall_coverage_ratio: number;
  paragraph_summaries: ParagraphSummary[];
  preview_words: PreviewWord[];
}

export interface HistoryItem {
  session_id: string;
  document_id: string;
  title: string;
  url: string;
  status: string;
  started_at: string;
  ended_at: string | null;
  active_duration: number;
  total_duration: number;
  estimated_coverage: number;
  current_reading_speed: number;
  tracking_quality: string;
}

export interface PacePoint {
  label: string;
  reading_wpm: number;
  baseline_wpm: number;
  coverage_pct: number;
}

export interface HeatmapCell {
  day: string;
  slot: string;
  minutes: number;
  level: number;
}

export interface SettingsData {
  preferred_reading_speed_wpm: number;
  camera_index: number;
  camera_fps: number;
  calibration_point_duration_sec: number;
  min_calibration_confidence: number;
  retain_article_text: boolean;
  enable_debug_traces: boolean;
  show_camera_preview: boolean;
}

export interface UiOverview {
  api_base_url: string;
  pairing_code: string;
  extension_connected: boolean;
  camera: CameraStatusResponse;
  calibrated: boolean;
  calibration_active: boolean;
  calibration_profile: CalibrationSummary | null;
  tracking_status: string;
  viewport: ViewportPayload | null;
  latest_gaze: {
    x: number;
    y: number;
    confidence: number;
    tracking_valid: boolean;
    status: string;
  } | null;
  latest_features: {
    face_detected: boolean;
    face_count: number;
    blink_detected: boolean;
    mean_ear: number;
    eye_visibility: number;
    lighting_score: number;
  } | null;
  document: DocumentResponse | null;
  session: SessionResponse | null;
  progress: LiveProgress | null;
  settings: SettingsData;
  history: HistoryItem[];
  pace_series: PacePoint[];
  activity_heatmap: HeatmapCell[];
}

export interface ReadingReport {
  session_id: string;
  document_id: string;
  article_title: string;
  article_url: string;
  total_words: number;
  total_lines: number;
  total_paragraphs: number;
  estimated_reading_seconds: number;
  actual_session_duration_seconds: number;
  active_reading_duration_seconds: number;
  away_duration_seconds: number;
  estimated_reading_speed_wpm: number;
  estimated_word_coverage_count: number;
  estimated_word_coverage_ratio: number;
  covered_lines_count: number;
  covered_paragraphs_count: number;
  potentially_skipped_paragraphs: number[];
  revisited_paragraphs: number[];
  revisit_event_count: number;
  tracking_quality: string;
  calibration_confidence: number | null;
  calibration_quality: string;
  generated_at: string;
  paragraph_summaries: ParagraphSummary[];
  disclaimer: string;
}

export type NavTab = "dashboard" | "article" | "calibration" | "session" | "reports" | "settings";
