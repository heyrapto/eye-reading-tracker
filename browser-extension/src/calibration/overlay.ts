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
    options: { autoStartSession?: boolean } = {},
  ): Promise<void> {
    this.destroy();
    this.cancelled = false;

    const targets = initialState.targets;
    if (targets.length === 0) {
      return;
    }

    const overlay = document.createElement("div");
    overlay.id = OVERLAY_ID;
    Object.assign(overlay.style, {
      position: "fixed",
      inset: "0",
      zIndex: "2147483647",
      background: "rgba(5, 5, 7, 0.93)",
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
      width: "min(450px, 90vw)",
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

    const topStack = document.createElement("div");
    Object.assign(topStack.style, {
      position: "fixed",
      top: "22px",
      left: "50%",
      transform: "translateX(-50%)",
      display: "none",
      flexDirection: "column",
      alignItems: "center",
      gap: "8px",
      zIndex: "2147483647",
    });

    const banner = document.createElement("div");
    Object.assign(banner.style, {
      padding: "10px 18px",
      borderRadius: "9999px",
      background: "rgba(20, 20, 24, 0.96)",
      border: "1px solid #2b2b34",
      fontSize: "13px",
      fontWeight: "500",
      textAlign: "center",
    });

    const issueBox = document.createElement("div");
    Object.assign(issueBox.style, {
      display: "none",
      padding: "10px 16px",
      borderRadius: "14px",
      background: "rgba(127, 29, 29, 0.92)",
      border: "1px solid #ef4444",
      color: "#fecaca",
      fontSize: "13px",
      fontWeight: "500",
      alignItems: "center",
      gap: "10px",
      boxShadow: "0 12px 32px rgba(239, 68, 68, 0.25)",
    });

    const issueText = document.createElement("span");
    const retryPointBtn = document.createElement("button");
    retryPointBtn.textContent = "Retry Point";
    Object.assign(retryPointBtn.style, {
      border: "none",
      borderRadius: "9999px",
      padding: "5px 12px",
      background: "#ffffff",
      color: "#09090b",
      fontSize: "12px",
      fontWeight: "600",
      cursor: "pointer",
      display: "none",
    });
    const cancelBtn = document.createElement("button");
    cancelBtn.textContent = "Cancel";
    Object.assign(cancelBtn.style, {
      border: "1px solid rgba(255,255,255,0.28)",
      borderRadius: "9999px",
      padding: "5px 12px",
      background: "transparent",
      color: "#ffffff",
      fontSize: "12px",
      fontWeight: "500",
      cursor: "pointer",
    });
    issueBox.appendChild(issueText);
    issueBox.appendChild(retryPointBtn);
    issueBox.appendChild(cancelBtn);

    topStack.appendChild(banner);
    topStack.appendChild(issueBox);

    const dot = document.createElement("div");
    Object.assign(dot.style, {
      position: "fixed",
      width: "36px",
      height: "36px",
      borderRadius: "9999px",
      background: "#7c5cff",
      border: "3px solid #ffffff",
      boxShadow: "0 0 24px rgba(124, 92, 255, 0.85)",
      transform: "translate(-50%, -50%)",
      transition: "left 240ms ease, top 240ms ease, background 140ms ease, box-shadow 140ms ease",
      display: "none",
      alignItems: "center",
      justifyContent: "center",
    });

    const dotCounter = document.createElement("span");
    Object.assign(dotCounter.style, {
      fontSize: "11px",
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

    cancelBtn.addEventListener("click", () => {
      this.cancelled = true;
      this.destroy();
      void callbacks.onCancel();
    });

    overlay.appendChild(card);
    overlay.appendChild(topStack);
    overlay.appendChild(dot);
    document.documentElement.appendChild(overlay);
    this.container = overlay;

    try {
      // Stage 1: Real-time Camera & Face Readiness Test before points appear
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
      topStack.style.display = "flex";
      dot.style.display = "flex";

      // Stage 2: Strict per-point capture with real-time red error feedback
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

        let retryRequested = false;
        retryPointBtn.onclick = () => {
          retryRequested = true;
        };

        await callbacks.onSelectPoint(target.point_index);
        let pointStartedAt = performance.now();
        let lastProgressAt = pointStartedAt;
        let lastValidCount = 0;

        while (!this.cancelled) {
          if (retryRequested) {
            retryRequested = false;
            await callbacks.onSelectPoint(target.point_index);
            pointStartedAt = performance.now();
            lastProgressAt = pointStartedAt;
            lastValidCount = 0;
            retryPointBtn.style.display = "none";
          }

          await new Promise<void>((r) => window.setTimeout(r, 150));
          const now = performance.now();
          const elapsed = now - pointStartedAt;

          let st: CalibrationStateResponse | null = null;
          let pollError: string | null = null;
          try {
            st = await callbacks.onPollCalibrationState();
          } catch (err) {
            pollError = err instanceof Error ? err.message : "Lost connection to desktop app.";
          }

          const required = st?.required_samples_per_point ?? initialState.required_samples_per_point ?? 8;
          const validCount = st?.collected_valid_samples ?? 0;
          if (validCount > lastValidCount) {
            lastValidCount = validCount;
            lastProgressAt = now;
          }

          const stalledMs = now - lastProgressAt;
          const liveIssue = pollError ?? st?.live_issue ?? null;
          const hasIssue =
            liveIssue !== null || (stalledMs > 1800 && validCount < required);

          dotCounter.textContent = `${Math.min(validCount, required)}/${required}`;

          if (hasIssue) {
            // Turn dot RED and display the exact issue to the user
            dot.style.background = "#ef4444";
            dot.style.boxShadow = "0 0 28px rgba(239, 68, 68, 0.95)";
            dotCounter.style.color = "#ffffff";
            issueBox.style.display = "flex";
            issueText.textContent =
              liveIssue ??
              `Cannot capture steady eye samples (${validCount}/${required}). Keep your eyes steadily on the red dot.`;
            retryPointBtn.style.display = stalledMs > 3000 ? "inline-block" : "none";
            banner.textContent = `${phaseLabel} ${i + 1}/${targets.length} — Issue detected, waiting for valid eye lock`;
          } else {
            issueBox.style.display = "none";
            retryPointBtn.style.display = "none";
            const locked = validCount > 0;
            dot.style.background = locked
              ? "#b5e642"
              : target.is_validation
                ? "#c4b5fd"
                : "#7c5cff";
            dot.style.boxShadow = locked
              ? "0 0 26px rgba(181, 230, 66, 0.9)"
              : "0 0 24px rgba(124, 92, 255, 0.85)";
            dotCounter.style.color = "#050507";
            banner.textContent = `${phaseLabel} ${i + 1}/${targets.length} — ${
              locked
                ? `Capturing eye samples (${validCount}/${required})`
                : "Look directly at the circle..."
            } (Esc to cancel)`;
          }

          // ONLY advance once we actually captured the required valid samples on this point!
          if (st?.point_ready && validCount >= required && elapsed >= 900) {
            dot.style.background = "#b5e642";
            dotCounter.textContent = "✓";
            await new Promise<void>((r) => window.setTimeout(r, 180));
            break;
          }
        }
      }

      if (this.cancelled) {
        return;
      }

      dot.style.display = "none";
      topStack.style.display = "none";
      card.style.display = "flex";
      card.innerHTML = `<div style="font-size:15px;font-weight:600;">Validating calibration on holdout points...</div>`;

      const finalState = await callbacks.onFinish();
      if (!finalState.calibrated) {
        await this.showFailureCard(
          card,
          finalState.error_message ??
            "Calibration did not meet minimum accuracy. Ensure even lighting and hold steady on each dot.",
          callbacks,
        );
        return;
      }

      await this.showResultCard(card, finalState, callbacks, Boolean(options.autoStartSession));
    } catch (err) {
      if (!this.cancelled) {
        dot.style.display = "none";
        topStack.style.display = "none";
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
        const pitchBlack = Boolean(cam && cam.running && cam.lighting_score < 0.02);
        const singleFace = Boolean(cam?.face_detected && cam.face_count === 1);
        const eyesOk = Boolean(cam && cam.eye_visibility >= 0.4 && !cam.blink_detected);
        const lightOk = Boolean(cam && cam.lighting_score >= 0.16);
        const allReady = camOk && singleFace && eyesOk && lightOk;

        card.innerHTML = `
          <div style="font-size:17px;font-weight:600;">Pre-Reading Camera Check</div>
          <div style="font-size:13px;color:#8e8e93;line-height:1.5;">
            Center your face in front of the webcam before we run the 9-point eye calibration.
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;background:#0c0c0f;border:1px solid #222228;border-radius:12px;padding:12px;font-size:13px;">
            <div>${camOk ? "✅" : "🔴"} Camera feed: <strong>${camOk ? "Active" : cam?.camera_state ?? "Starting..."}</strong></div>
            <div>${singleFace ? "✅" : "🔴"} Face lock: <strong>${
              pitchBlack
                ? "Camera feed is black — uncover webcam / open lid"
                : !cam?.face_detected
                  ? "No face detected — look at screen"
                  : cam.face_count > 1
                    ? "Multiple faces in frame"
                    : "Single face centered"
            }</strong></div>
            <div>${eyesOk ? "✅" : "🔴"} Eye landmarks: <strong>${
              cam?.blink_detected ? "Blink detected" : eyesOk ? "Clear & visible" : "Adjust angle / distance"
            }</strong></div>
            <div>${lightOk ? "✅" : "🔴"} Lighting: <strong>${
              pitchBlack
                ? "Pitch black (0% luma — check webcam cover)"
                : lightOk
                  ? "Good"
                  : "Too dim — brighten screen/room"
            }</strong></div>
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
            cam.lighting_score >= 0.16;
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
        <div id="rt-cal-result-err" style="display:none;font-size:12px;color:#fecaca;background:rgba(127,29,29,0.55);border:1px solid #ef4444;border-radius:10px;padding:10px;line-height:1.45;"></div>
        <div style="display:flex;gap:10px;">
          ${
            callbacks.onStartReadingAfter
              ? `<button id="rt-cal-start" style="flex:1;border:none;border-radius:9999px;padding:10px 16px;background:#ffffff;color:#09090b;font-weight:600;cursor:pointer;">Start Reading Now →</button>`
              : ""
          }
          <button id="rt-cal-retry" style="border:1px solid #2b2b34;border-radius:9999px;padding:10px 14px;background:#1f1f24;color:#ffffff;font-weight:500;cursor:pointer;">Recalibrate</button>
          ${
            !autoStartSession
              ? `<button id="rt-cal-done" style="border:1px solid #2b2b34;border-radius:9999px;padding:10px 14px;background:#1f1f24;color:#ffffff;font-weight:500;cursor:pointer;">Done</button>`
              : ""
          }
        </div>
      `;

      const startBtn = card.querySelector("#rt-cal-start") as HTMLButtonElement | null;
      const errBox = card.querySelector("#rt-cal-result-err") as HTMLDivElement | null;

      startBtn?.addEventListener("click", async () => {
        if (!callbacks.onStartReadingAfter) {
          resolve();
          return;
        }
        startBtn.disabled = true;
        startBtn.textContent = "Starting session...";
        if (errBox) {
          errBox.style.display = "none";
        }
        try {
          await callbacks.onStartReadingAfter();
          resolve();
        } catch (err) {
          const msg = err instanceof Error ? err.message : "Could not start reading session.";
          if (errBox) {
            errBox.textContent = msg;
            errBox.style.display = "block";
          }
          startBtn.disabled = false;
          startBtn.textContent = "Start Reading Now →";
        }
      });

      card.querySelector("#rt-cal-done")?.addEventListener("click", () => resolve());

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
        <div style="font-size:17px;font-weight:600;color:#fca5a5;">Calibration Issue</div>
        <div style="font-size:13px;color:#fecaca;background:rgba(127,29,29,0.45);border:1px solid #ef4444;border-radius:12px;padding:12px;line-height:1.5;">${message}</div>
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
