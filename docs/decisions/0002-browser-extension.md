# ADR 0002: Chrome Manifest V3 Extension for Article & Geometry Extraction

## Status
Accepted

## Context
Reading progress cannot rely on scroll events or OCR over screenshots in the browser MVP because browser pages already expose structured DOM text and exact CSS word rectangles via `Range.getBoundingClientRect()`.

## Decision
Use a lightweight Manifest V3 TypeScript Chrome extension (`activeTab`, `scripting`, `storage`) that extracts article containers, segments words via `Intl.Segmenter`, computes throttled visible word bounding boxes via the Range API, and communicates exclusively through its background service worker to the local loopback FastAPI API.
