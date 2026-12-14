# ADR 0003: 100% Local Processing & Explicit Consent

## Status
Accepted

## Context
Webcam eye tracking touches sensitive personal signals and reading behavior. Sending frames or article contents to cloud APIs violates user privacy and adds latency.

## Decision
Run all OpenCV capture, MediaPipe Face Landmarker inference, gaze regression, and reading analysis locally on the user's machine. Require explicit user action to activate the webcam, never save webcam footage, bind the local API strictly to `127.0.0.1` with pairing + Bearer authentication, and omit full article text from persistence by default.
