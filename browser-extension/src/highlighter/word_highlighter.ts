import type { WordDomRef } from "../extraction/word_segmenter";
import type { LiveTrackingResponse } from "../shared/types";

const HIGHLIGHT_ID = "rt-word-highlight-box";
const GAZE_DOT_ID = "rt-gaze-dot";
const PILL_ID = "rt-session-pill";

export class WordHighlighter {
  private highlightBox: HTMLDivElement | null = null;
  private gazeDot: HTMLDivElement | null = null;
  private statusPill: HTMLDivElement | null = null;
  private range: Range = document.createRange();

  private ensureElements(): void {
    if (this.highlightBox !== null) {
      return;
    }

    const box = document.createElement("div");
    box.id = HIGHLIGHT_ID;
    Object.assign(box.style, {
      position: "fixed",
      zIndex: "2147483640",
      pointerEvents: "none",
      background: "rgba(124, 92, 255, 0.24)",
      borderBottom: "2px solid #b5e642",
      borderRadius: "4px",
      boxShadow: "0 0 12px rgba(124, 92, 255, 0.25)",
      transition: "left 85ms ease, top 85ms ease, width 85ms ease, height 85ms ease",
      display: "none",
    });

    const dot = document.createElement("div");
    dot.id = GAZE_DOT_ID;
    Object.assign(dot.style, {
      position: "fixed",
      zIndex: "2147483641",
      pointerEvents: "none",
      width: "10px",
      height: "10px",
      borderRadius: "9999px",
      background: "rgba(181, 230, 66, 0.72)",
      border: "1.5px solid #050507",
      transform: "translate(-50%, -50%)",
      transition: "left 90ms linear, top 90ms linear",
      display: "none",
    });

    const pill = document.createElement("div");
    pill.id = PILL_ID;
    Object.assign(pill.style, {
      position: "fixed",
      bottom: "16px",
      right: "16px",
      zIndex: "2147483642",
      pointerEvents: "none",
      background: "rgba(18, 18, 21, 0.92)",
      border: "1px solid #2b2b34",
      color: "#ffffff",
      borderRadius: "9999px",
      padding: "7px 14px",
      fontFamily: "-apple-system, BlinkMacSystemFont, 'Inter', sans-serif",
      fontSize: "12px",
      fontWeight: "600",
      boxShadow: "0 8px 24px rgba(0,0,0,0.45)",
      display: "flex",
      alignItems: "center",
      gap: "8px",
    });

    document.documentElement.appendChild(box);
    document.documentElement.appendChild(dot);
    document.documentElement.appendChild(pill);
    this.highlightBox = box;
    this.gazeDot = dot;
    this.statusPill = pill;
  }

  public update(live: LiveTrackingResponse, domRefs: readonly WordDomRef[]): void {
    this.ensureElements();
    if (!this.highlightBox || !this.gazeDot || !this.statusPill) {
      return;
    }

    const pct = Math.round(live.estimated_coverage * 100);
    const wpm = Math.round(live.current_reading_speed);
    const isReading =
      live.status === "active" && live.tracking_status === "looking_at_article";
    const statusDotColor = isReading
      ? "#b5e642"
      : live.status === "paused"
        ? "#a78bfa"
        : "#f59e0b";
    const stateLabel =
      live.status === "paused"
        ? "Paused"
        : live.tracking_status === "looking_at_article"
          ? "Tracking"
          : live.tracking_status.replaceAll("_", " ");

    this.statusPill.innerHTML = `<span style="width:7px;height:7px;border-radius:9999px;background:${statusDotColor};display:inline-block;"></span><span>${stateLabel} • ${pct}% • ${wpm} WPM</span>`;

    if (
      isReading &&
      live.gaze_valid &&
      live.gaze_x !== null &&
      live.gaze_y !== null
    ) {
      this.gazeDot.style.display = "block";
      this.gazeDot.style.left = `${live.gaze_x}px`;
      this.gazeDot.style.top = `${live.gaze_y}px`;
    } else {
      this.gazeDot.style.display = "none";
    }

    if (!isReading || live.current_word_index === null) {
      this.highlightBox.style.display = "none";
      return;
    }

    const ref = domRefs[live.current_word_index];
    if (!ref || (ref.node.nodeValue?.length ?? 0) < ref.endOffset) {
      this.highlightBox.style.display = "none";
      return;
    }

    try {
      this.range.setStart(ref.node, ref.startOffset);
      this.range.setEnd(ref.node, ref.endOffset);
      const rect = this.range.getBoundingClientRect();
      if (
        rect.width <= 0 ||
        rect.height <= 0 ||
        rect.bottom < 0 ||
        rect.top > window.innerHeight
      ) {
        this.highlightBox.style.display = "none";
        return;
      }

      this.highlightBox.style.display = "block";
      this.highlightBox.style.left = `${rect.left - 3}px`;
      this.highlightBox.style.top = `${rect.top - 2}px`;
      this.highlightBox.style.width = `${rect.width + 6}px`;
      this.highlightBox.style.height = `${rect.height + 4}px`;
    } catch {
      this.highlightBox.style.display = "none";
    }
  }

  public destroy(): void {
    this.highlightBox?.remove();
    this.gazeDot?.remove();
    this.statusPill?.remove();
    this.highlightBox = null;
    this.gazeDot = null;
    this.statusPill = null;
  }
}
