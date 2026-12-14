# Manual Testing Checklist

Verify the desktop application and Chrome extension against the reproducible test pages in `tests/fixtures/pages/` (`semantic_article.html`, `main_container.html`, `dynamic_article.html`) as well as live web articles across the following conditions:

- **Lighting conditions:** Good front lighting vs. dim/low lighting (verify lighting score drops and unreliable frames are rejected rather than counted as read).
- **Camera positions:** Laptop built-in webcam centered vs. angled external webcam.
- **Screen sizes & zoom levels:** Laptop display vs. external monitor; 100%, 125%, and 150% browser zoom (verify calibration invalidates and prompts recalibration on zoom/resize).
- **Article lengths & layouts:** Short articles, long multi-scroll articles, semantic `<article>`, `<main>`, scored `<div>` containers, manual area selection, and dynamic DOM appends.
- **Resilience:** Disconnect webcam mid-session (verify `DISCONNECTED` state without UI freeze) and stop/restart the desktop app (verify session history and calibration profiles survive restart).
