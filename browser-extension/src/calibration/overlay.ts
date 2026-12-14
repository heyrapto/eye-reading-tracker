import type {
  CalibrationStateResponse,
  CalibrationTargetSchema,
  CameraStatusResponse,
} from "../shared/types";

const OVERLAY_ID = "rt-calibration-overlay";

export interface CalibrationOverlayCallbacks {
  onPollCamera: () => Promise<CameraStatusResponse>;
  onPollCalibrationState: () => Promise<CalibrationStateResponse>;
  onSelectPoint: (pointIndex: number) => Promise<void>;
  onFinish: () => Promise<CalibrationStateResponse>;
  onCancel: () => Promise<void>;
  onStartReadingAfter?: () => Promise<void>;
  onRecalibrate?: () => Promise<void>;
}

export class CalibrationOverlay {
  private container: HTMLDivElement | null = null;
  private cancelled = false;

  public isActive(): boolean {
    return this.container !== null;
  }

  public async run(
    initialState: CalibrationStateResponse,
    callbacks: CalibrationOverlayCallbacks,
    options: { autoStartSession?: boolean; targetSamplesPerPoint?: number } = {},
  ): Promise<void> {
    this.destroy();
    this.cancelled = false;

    const targets = initialState.targets;
    if (targets.length === 0) {
      return;
    }
    const targetSamples = options.targetSamplesPerPoint ?? 8;

    const overlay = document.createElement("div");
    overlay.id = OVERLAY_ID;
    Object.assign(overlay.style, {
      position: "fixed",
      inset: "0",
      zIndex: "2147483647",
      background: "rgba(5, 5, 7, 0.92)",
      color: "#ffffff",
      fontFamily: "-apple-system, BlinkMacSystemFont, 'Inter', sans-serif",
      display: "flex",
      flexDirection: "column",
      alignItems: "center",
      justifyContent: "center",
      userSelect: "none",
    });

    const card = document.createElement("div");
    Object.assign(card.style, {
      width: "min(440px, 90vw)",
      background: "#141418",
      border: "1px solid #2b2b34",
      borderRadius: "20px",
      padding: "24px",
      display: "flex",
      flexDirection: "column",
      gap: "14px",
      boxShadow: "0 24px 60px rgba(0,0,0,0.65)",
      textAlign: "left",
    });

    const banner = document.createElement("div");
    Object.assign(banner.style, {
      position: "fixed",
      top: "24px",
      left: "50%",
      transform: "translateX(-50%)",
      padding: "10px 18px",
      borderRadius: "9999px",
      background: "rgba(20, 20, 24, 0.96)",
      border: "1px solid #2b2b34",
      fontSize: "13px",
      fontWeight: "500",
      textAlign: "center",
      display: "none",
      pointerEvents: "none",
    });

    const dot = document.createElement("div");
    Object.assign(dot.style, {
      position: "fixed",
      width: "34px",
      height: "34px",
      borderRadius: "9999px",
      background: "#7c5cff",
      border: "3px solid #ffffff",
      boxShadow: "0 0 24px rgba(124, 92, 255, 0.85)",
      transform: "translate(-50%, -50%)",
      transition: "left 240ms ease, top 240ms ease, background 150ms ease",
      display: "none",
      alignItems: "center",
      justifyContent: "center",
    });

    const dotCounter = document.createElement("span");
    Object.assign(dotCounter.style, {
      fontSize: "10px",
      fontWeight: "700",
      color: "#050507",
    });
    dot.appendChild(dotCounter);

    const onKeyDown = (ev: KeyboardEvent): void => {
      if (ev.key === "Escape") {
        this.cancelled = true;
        this.destroy();
        void callbacks.onCancel();
      }
    };
    window.addEventListener("keydown", onKeyDown, true);

    overlay.appendChild(card);
    overlay.appendChild(banner);
    overlay.appendChild(dot);
    document.documentElement.appendChild(overlay);
    this.container = overlay;

    try {
      // Stage 1: Real-time Camera & Face Readiness Test before dots start
      const ready = await this.runCameraCheckStage(card, callbacks.onPollCamera, () => {
        this.cancelled = true;
      });
      if (!ready || this.cancelled) {
        if (this.cancelled) {
          await callbacks.onCancel();
        }
        return;
      }

      card.style.display = "none";
      banner.style.display = "block";
      dot.style.display = "flex";

      // Stage 2: Real-time 9-point (+ validation) sample tracking
      for (let i = 0; i < targets.length; i += 1) {
        if (this.cancelled) {
          return;
        }
        const target: CalibrationTargetSchema | undefined = targets[i];
        if (!target) {
          continue;
        }
        const phaseLabel = target.is_validation ? "Validation" : "Calibration";
        dot.style.left = `${target.target_x}px`;
        dot.style.top = `${target.target_y}px`;
        dot.style.background = target.is_validation ? "#c4b5fd" : "#7c5cff";
        dotCounter.textContent = "0";

        await callbacks.onSelectPoint(target.point_index);

        const startedAt = performance.now();
        const maxWaitMs = 4200;
        const minDisplayMs = 1150;

        while (!this.cancelled) {
          await new Promise<void>((r) => window.setTimeout(r, 160));
          const elapsed = performance.now() - startedAt;
          let st: CalibrationStateResponse | null = null;
          try {
            st = await callbacks.onPollCalibrationState();
          } catch {
            st = null;
          }
          const validCount = st?.collected_valid_samples ?? 0;
          dotCounter.textContent = `${Math.min(validCount, targetSamples)}`;
          const locked = validCount >= 2;
          dot.style.background = locked
            ? "#b5e642"
            : target.is_validation
              ? "#c4b5fd"
              : "#7c5cff";

          banner.textContent = `${phaseLabel} ${i + 1}/${targets.length} — ${
            locked
              ? `Tracking eyes (${validCount}/${targetSamples} samples)`
              : "Look steadily at the circle..."
          } (Esc to cancel)`;

          if (elapsed >= minDisplayMs && validCount >= targetSamples) {
            break;
          }
          if (elapsed >= maxWaitMs) {
            break;
          }
        }
      }

      if (this.cancelled) {
        return;
      }

      dot.style.display = "none";
      banner.style.display = "none";
      card.style.display = "flex";
      card.innerHTML = `<div style="font-size:15px;font-weight:600;">Computing holdout validation...</div>`;

      const finalState = await callbacks.onFinish();
      await this.showResultCard(card, finalState, callbacks, Boolean(options.autoStartSession));
    } catch (err) {
      if (!this.cancelled) {
        dot.style.display = "none";
        banner.style.display = "none";
        card.style.display = "flex";
        const msg = err instanceof Error ? err.message : "Calibration failed";
        await this.showFailureCard(card, msg, callbacks);
      }
    } finally {
      window.removeEventListener("keydown", onKeyDown, true);
      this.destroy();
    }
  }

  private async runCameraCheckStage(
    card: HTMLDivElement,
    onPollCamera: () => Promise<CameraStatusResponse>,
    onAbort: () => void,
  ): Promise<boolean> {
    return await new Promise<boolean>((resolve) => {
      let steadyFrames = 0;
      let done = false;

      const cleanup = (ok: boolean): void => {
        if (done) return;
        done = true;
        window.clearInterval(timer);
        resolve(ok);
      };

      const render = (cam: CameraStatusResponse | null, msg?: string): void => {
        const camOk = Boolean(cam?.running);
        const singleFace = Boolean(cam?.face_detected && cam.face_count === 1);
        const eyesOk = Boolean(cam && cam.eye_visibility >= 0.4 && !cam.blink_detected);
        const lightOk = Boolean(cam && cam.lighting_score >= 0.18);
        const allReady = camOk && singleFace && eyesOk && lightOk;

        card.innerHTML = `
          <div style="font-size:17px;font-weight:600;">Pre-Reading Camera Check</div>
          <div style="font-size:13px;color:#8e8e93;line-height:1.5;">
            Center your face in front of the webcam before we run the 9-point eye calibration.
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;background:#0c0c0f;border:1px solid #222228;border-radius:12px;padding:12px;font-size:13px;">
            <div>${camOk ? "✅" : "⏳"} Camera feed: <strong>${camOk ? "Active" : cam?.camera_state ?? "Starting..."}</strong></div>
            <div>${singleFace ? "✅" : "⏳"} Face lock: <strong>${
              !cam?.face_detected
                ? "Looking for face..."
                : (cam.face_count > 1 ? "Multiple faces in frame" : "Single face centered")
            }</strong></div>
            <div>${eyesOk ? "✅" : "⏳"} Eye landmarks: <strong>${
              cam?.blink_detected ? "Blink detected" : eyesOk ? "Clear & visible" : "Adjust angle / distance"
            }</strong></div>
            <div>${lightOk ? "✅" : "⚠️"} Lighting: <strong>${lightOk ? "Good" : "Low light — brighten screen/room"}</strong></div>
          </div>
          ${msg ? `<div style="font-size:12px;color:#fca5a5;">${msg}</div>` : ""}
          <div style="display:flex;gap:10px;margin-top:4px;">
            <button id="rt-cam-continue" style="flex:1;border:none;border-radius:9999px;padding:10px 14px;background:#ffffff;color:#09090b;font-weight:600;cursor:pointer;" ${
              allReady ? "" : "disabled"
            }>${allReady ? "Start Calibration →" : "Waiting for steady face lock..."}</button>
            <button id="rt-cam-cancel" style="border:1px solid #2b2b34;border-radius:9999px;padding:10px 14px;background:#1f1f24;color:#ffffff;font-weight:500;cursor:pointer;">Cancel</button>
          </div>
        `;

        card.querySelector("#rt-cam-continue")?.addEventListener("click", () => cleanup(true));
        card.querySelector("#rt-cam-cancel")?.addEventListener("click", () => {
          onAbort();
          cleanup(false);
        });
      };

      render(null);

      const timer = window.setInterval(async () => {
        try {
          const cam = await onPollCamera();
          const ready =
            cam.running &&
            cam.face_detected &&
            cam.face_count === 1 &&
            cam.eye_visibility >= 0.4 &&
            !cam.blink_detected &&
            cam.lighting_score >= 0.18;
          steadyFrames = ready ? steadyFrames + 1 : 0;
          render(cam);
          if (steadyFrames >= 4) {
            cleanup(true);
          }
        } catch (err) {
          render(null, err instanceof Error ? err.message : "Unable to check camera status");
        }
      }, 220);
    });
  }

  private async showResultCard(
    card: HTMLDivElement,
    state: CalibrationStateResponse,
    callbacks: CalibrationOverlayCallbacks,
    autoStartSession: boolean,
  ): Promise<void> {
    await new Promise<void>((resolve) => {
      const qual = (state.calibration_quality ?? "fair").toUpperCase();
      const errPx = state.mean_error_px !== null ? `${Math.round(state.mean_error_px)} px` : "—";
      const confPct =
        state.calibration_confidence !== null
          ? `${Math.round(state.calibration_confidence * 100)}%`
          : "—";

      card.innerHTML = `
        <div style="font-size:18px;font-weight:600;">Calibration Complete</div>
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;background:#0c0c0f;border:1px solid #222228;border-radius:12px;padding:12px;">
          <div><div style="font-size:11px;color:#8e8e93;">Quality</div><strong style="color:#b5e642;">${qual}</strong></div>
          <div><div style="font-size:11px;color:#8e8e93;">Mean Error</div><strong>${errPx}</strong></div>
          <div><div style="font-size:11px;color:#8e8e93;">Confidence</div><strong>${confPct}</strong></div>
        </div>
        <div style="display:flex;gap:10px;">
          <button id="rt-cal-start" style="flex:1;border:none;border-radius:9999px;padding:10px 16px;background:#ffffff;color:#09090b;font-weight:600;cursor:pointer;">${
            autoStartSession ? "Start Reading Now →" : "Done"
          }</button>
          <button id="rt-cal-retry" style="border:1px solid #2b2b34;border-radius:9999px;padding:10px 14px;background:#1f1f24;color:#ffffff;font-weight:500;cursor:pointer;">Recalibrate</button>
        </div>
      `;

      card.querySelector("#rt-cal-start")?.addEventListener("click", async () => {
        if (autoStartSession && callbacks.onStartReadingAfter) {
          await callbacks.onStartReadingAfter();
        }
        resolve();
      });
      card.querySelector("#rt-cal-retry")?.addEventListener("click", async () => {
        resolve();
        if (callbacks.onRecalibrate) {
          await callbacks.onRecalibrate();
        }
      });
    });
  }

  private async showFailureCard(
    card: HTMLDivElement,
    message: string,
    callbacks: CalibrationOverlayCallbacks,
  ): Promise<void> {
    await new Promise<void>((resolve) => {
      card.innerHTML = `
        <div style="font-size:17px;font-weight:600;color:#fca5a5;">Calibration Needs Retry</div>
        <div style="font-size:13px;color:#8e8e93;line-height:1.5;">${message}</div>
        <div style="display:flex;gap:10px;">
          <button id="rt-cal-retry" style="flex:1;border:none;border-radius:9999px;padding:10px 16px;background:#ffffff;color:#09090b;font-weight:600;cursor:pointer;">Try Again</button>
          <button id="rt-cal-close" style="border:1px solid #2b2b34;border-radius:9999px;padding:10px 14px;background:#1f1f24;color:#ffffff;font-weight:500;cursor:pointer;">Close</button>
        </div>
      `;
      card.querySelector("#rt-cal-retry")?.addEventListener("click", async () => {
        resolve();
        if (callbacks.onRecalibrate) {
          await callbacks.onRecalibrate();
        }
      });
      card.querySelector("#rt-cal-close")?.addEventListener("click", () => resolve());
    });
  }

  public destroy(): void {
    if (this.container !== null) {
      this.container.remove();
      this.container = null;
    }
  }
}
