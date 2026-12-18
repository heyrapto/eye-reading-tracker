import { CalibrationOverlay } from "../calibration/overlay";
import { detectArticleContainer } from "../extraction/article_extractor";
import { extractSegmentedArticle, type SegmentedArticle } from "../extraction/word_segmenter";
import { captureViewportPayload, measureVisibleWordGeometry } from "../geometry/word_geometry";
import { WordHighlighter } from "../highlighter/word_highlighter";
import type {
  BackgroundToContentMessage,
  ContentToBackgroundMessage,
} from "../messaging/protocol";
import type {
  CalibrationStateResponse,
  CameraStatusResponse,
  CreateDocumentRequest,
  ExtractedArticleSummary,
  LiveTrackingResponse,
  ViewportPayload,
} from "../shared/types";

declare global {
  interface Window {
    __readingTrackerInjected?: boolean;
  }
}

if (!window.__readingTrackerInjected) {
  window.__readingTrackerInjected = true;

  let manualRoot: HTMLElement | null = null;
  let articleRoot: HTMLElement | null = null;
  let segmented: SegmentedArticle | null = null;
  let activeSessionId: string | null = null;
  let lastSummary: ExtractedArticleSummary | null = null;
  let mutationObserver: MutationObserver | null = null;
  let layoutThrottleTimer: number | null = null;
  let mutationDebounceTimer: number | null = null;
  let liveHighlightTimer: number | null = null;
  let selectorCleanup: (() => void) | null = null;
  const calibrationOverlay = new CalibrationOverlay();
  const wordHighlighter = new WordHighlighter();

  async function sendToBackground<T>(msg: ContentToBackgroundMessage): Promise<T> {
    const res = (await chrome.runtime.sendMessage(msg)) as {
      ok?: boolean;
      data?: T;
      error?: string;
    };
    if (res && res.ok === false) {
      throw new Error(res.error ?? "Background error");
    }
    return (res?.data ?? res) as T;
  }

  function startLiveHighlightLoop(sessionId: string): void {
    stopLiveHighlightLoop();
    liveHighlightTimer = window.setInterval(async () => {
      if (activeSessionId !== sessionId || !segmented) {
        return;
      }
      try {
        const live = await sendToBackground<LiveTrackingResponse>({
          type: "POLL_LIVE_TRACKING",
          sessionId,
        });
        if (live.status === "completed" || live.status === "aborted") {
          activeSessionId = null;
          stopLiveHighlightLoop();
          return;
        }
        wordHighlighter.update(live, segmented.domRefs);
      } catch {
        // ignore transient polling error
      }
    }, 120);
  }

  function stopLiveHighlightLoop(): void {
    if (liveHighlightTimer !== null) {
      window.clearInterval(liveHighlightTimer);
      liveHighlightTimer = null;
    }
    wordHighlighter.destroy();
  }

  function buildDocumentPayload(): CreateDocumentRequest | null {
    if (!articleRoot || !segmented || segmented.words.length === 0 || !lastSummary) {
      return null;
    }
    return {
      title: lastSummary.title,
      url: window.location.href,
      paragraphs: segmented.paragraphs,
      words: segmented.words,
      viewport: captureViewportPayload(),
    };
  }

  function extractArticleOnly(forceRescan = false): {
    summary: ExtractedArticleSummary;
    viewport: ViewportPayload;
    payload: CreateDocumentRequest | null;
  } {
    if (!forceRescan && lastSummary && segmented && articleRoot && document.contains(articleRoot)) {
      return {
        summary: lastSummary,
        viewport: captureViewportPayload(),
        payload: buildDocumentPayload(),
      };
    }

    const detection = detectArticleContainer(document, manualRoot);
    if (!detection.root) {
      articleRoot = null;
      segmented = null;
      lastSummary = {
        status: "manual_required",
        strategy: "none",
        title: detection.title,
        url: window.location.href,
        wordCount: 0,
        paragraphCount: 0,
        message: "No article container detected automatically. Use 'Select Area' to choose manually.",
      };
      return {
        summary: lastSummary,
        viewport: captureViewportPayload(),
        payload: null,
      };
    }

    articleRoot = detection.root;
    segmented = extractSegmentedArticle(articleRoot);
    if (segmented.words.length === 0) {
      lastSummary = {
        status: "manual_required",
        strategy: detection.strategy,
        title: detection.title,
        url: window.location.href,
        wordCount: 0,
        paragraphCount: 0,
        message: "Detected container had no readable words.",
      };
      return {
        summary: lastSummary,
        viewport: captureViewportPayload(),
        payload: null,
      };
    }

    const viewport = captureViewportPayload();
    lastSummary = {
      status: "detected",
      strategy: detection.strategy,
      title: detection.title,
      url: window.location.href,
      wordCount: segmented.words.length,
      paragraphCount: segmented.paragraphs.length,
    };

    observeArticleMutations(articleRoot);

    if (activeSessionId !== null) {
      scheduleLayoutUpdate();
    }
    return {
      summary: lastSummary,
      viewport,
      payload: buildDocumentPayload(),
    };
  }

  function extractAndReport(forceRescan = false): ExtractedArticleSummary {
    const res = extractArticleOnly(forceRescan);
    if (res.payload !== null) {
      void sendToBackground({
        type: "ARTICLE_EXTRACTED",
        summary: res.summary,
        payload: res.payload,
      });
    }
    return res.summary;
  }

  function pushLayoutSnapshot(sessionId: string): void {
    if (!segmented) {
      return;
    }
    const viewport = captureViewportPayload();
    const words = measureVisibleWordGeometry(segmented.domRefs, viewport.viewport_id);
    void sendToBackground({
      type: "LAYOUT_UPDATED",
      sessionId,
      payload: { viewport, words },
    });
  }

  function scheduleLayoutUpdate(): void {
    if (activeSessionId === null) {
      return;
    }
    if (layoutThrottleTimer !== null) {
      return;
    }
    layoutThrottleTimer = window.setTimeout(() => {
      layoutThrottleTimer = null;
      if (activeSessionId !== null) {
        pushLayoutSnapshot(activeSessionId);
      }
    }, 150);
  }

  function observeArticleMutations(root: HTMLElement): void {
    if (mutationObserver !== null) {
      mutationObserver.disconnect();
    }
    mutationObserver = new MutationObserver((mutations) => {
      const meaningful = mutations.some(
        (m) => m.type === "childList" && (m.addedNodes.length > 0 || m.removedNodes.length > 0),
      );
      if (!meaningful) {
        return;
      }
      if (mutationDebounceTimer !== null) {
        window.clearTimeout(mutationDebounceTimer);
      }
      mutationDebounceTimer = window.setTimeout(() => {
        mutationDebounceTimer = null;
        if (activeSessionId !== null) {
          scheduleLayoutUpdate();
        }
      }, 400);
    });
    mutationObserver.observe(root, { childList: true, subtree: true });
  }

  function enterManualSelectionMode(): void {
    if (selectorCleanup !== null) {
      selectorCleanup();
    }

    const banner = document.createElement("div");
    banner.id = "rt-manual-selector-banner";
    Object.assign(banner.style, {
      position: "fixed",
      top: "12px",
      left: "50%",
      transform: "translateX(-50%)",
      zIndex: "2147483647",
      background: "#141418",
      color: "#ffffff",
      padding: "10px 16px",
      borderRadius: "9999px",
      border: "1px solid #7c5cff",
      fontFamily: "-apple-system, BlinkMacSystemFont, sans-serif",
      fontSize: "13px",
      boxShadow: "0 8px 24px rgba(0,0,0,0.45)",
    });
    banner.textContent = "Click the article section you want to track (Press Esc to cancel)";
    document.documentElement.appendChild(banner);

    let hovered: HTMLElement | null = null;
    let prevOutline = "";

    const clearHighlight = (): void => {
      if (hovered !== null) {
        hovered.style.outline = prevOutline;
        hovered = null;
      }
    };

    const onMouseOver = (ev: MouseEvent): void => {
      const target = ev.target;
      if (!(target instanceof HTMLElement) || target === banner) {
        return;
      }
      clearHighlight();
      hovered = target;
      prevOutline = target.style.outline;
      target.style.outline = "3px solid #7c5cff";
    };

    const onClick = (ev: MouseEvent): void => {
      ev.preventDefault();
      ev.stopPropagation();
      const target = ev.target;
      cleanup();
      if (target instanceof HTMLElement && target !== banner) {
        manualRoot = target;
        extractAndReport(true);
      }
    };

    const onKeyDown = (ev: KeyboardEvent): void => {
      if (ev.key === "Escape") {
        cleanup();
      }
    };

    const cleanup = (): void => {
      clearHighlight();
      banner.remove();
      document.removeEventListener("mouseover", onMouseOver, true);
      document.removeEventListener("click", onClick, true);
      window.removeEventListener("keydown", onKeyDown, true);
      selectorCleanup = null;
    };

    selectorCleanup = cleanup;
    document.addEventListener("mouseover", onMouseOver, true);
    document.addEventListener("click", onClick, true);
    window.addEventListener("keydown", onKeyDown, true);
  }

  window.addEventListener(
    "scroll",
    () => {
      if (activeSessionId !== null) {
        scheduleLayoutUpdate();
      }
    },
    { passive: true },
  );

  window.addEventListener("resize", () => {
    if (activeSessionId !== null) {
      const vp = captureViewportPayload();
      void sendToBackground({
        type: "SESSION_EVENT",
        sessionId: activeSessionId,
        eventType: "resize",
        viewport: vp,
      });
      scheduleLayoutUpdate();
    }
  });

  window.visualViewport?.addEventListener("resize", () => {
    if (activeSessionId !== null) {
      const vp = captureViewportPayload();
      void sendToBackground({
        type: "SESSION_EVENT",
        sessionId: activeSessionId,
        eventType: "zoom",
        viewport: vp,
      });
      scheduleLayoutUpdate();
    }
  });

  document.addEventListener("visibilitychange", () => {
    if (activeSessionId !== null) {
      void sendToBackground({
        type: "SESSION_EVENT",
        sessionId: activeSessionId,
        eventType: "visibility_change",
        visible: document.visibilityState === "visible",
      });
    }
  });

  chrome.runtime.onMessage.addListener((message: BackgroundToContentMessage, _sender, sendResponse) => {
    if (message.type === "EXTRACT_ARTICLE") {
      const extracted = extractArticleOnly(Boolean(message.forceRescan));
      sendResponse({
        summary: extracted.summary,
        viewport: extracted.viewport,
        payload: message.includePayload ? extracted.payload : undefined,
      });
      return true;
    }
    if (message.type === "ENTER_MANUAL_SELECTION") {
      enterManualSelectionMode();
      sendResponse({ ok: true });
      return true;
    }
    if (message.type === "SET_ACTIVE_SESSION") {
      activeSessionId = message.sessionId;
      if (activeSessionId !== null) {
        pushLayoutSnapshot(activeSessionId);
        startLiveHighlightLoop(activeSessionId);
      } else {
        stopLiveHighlightLoop();
      }
      sendResponse({ ok: true });
      return true;
    }
    if (message.type === "REQUEST_LAYOUT_SNAPSHOT") {
      activeSessionId = message.sessionId;
      pushLayoutSnapshot(message.sessionId);
      sendResponse({ ok: true });
      return true;
    }
    if (message.type === "START_CALIBRATION_OVERLAY") {
      const launchOverlay = (state: CalibrationStateResponse): void => {
        void calibrationOverlay.run(
          state,
          {
            onPollCamera: () => sendToBackground<CameraStatusResponse>({ type: "CALIBRATION_POLL_CAMERA" }),
            onPollCalibrationState: () =>
              sendToBackground<CalibrationStateResponse>({ type: "CALIBRATION_POLL_STATE" }),
            onSelectPoint: async (pointIndex) => {
              await sendToBackground({ type: "CALIBRATION_STEP_POINT", pointIndex });
            },
            onFinish: () => sendToBackground<CalibrationStateResponse>({ type: "CALIBRATION_FINISH" }),
            onCancel: async () => {
              await sendToBackground({ type: "CALIBRATION_CANCEL" });
            },
            onStartReadingAfter: async () => {
              await sendToBackground({ type: "CALIBRATION_START_READING_AFTER" });
            },
            onRecalibrate: async () => {
              const nextState = await sendToBackground<CalibrationStateResponse>({
                type: "CALIBRATION_RESTART",
                viewport: captureViewportPayload(),
              });
              launchOverlay(nextState);
            },
          },
          { autoStartSession: message.autoStartSession },
        );
      };
      launchOverlay(message.state);
      sendResponse({ started: true });
      return true;
    }
    if (message.type === "STOP_CALIBRATION_OVERLAY") {
      calibrationOverlay.destroy();
      sendResponse({ stopped: true });
      return true;
    }
    return false;
  });
}
