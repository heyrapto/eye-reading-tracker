import type { WordDomRef } from "../extraction/word_segmenter";
import type { ViewportPayload, WordGeometryPayload } from "../shared/types";

export function captureViewportPayload(viewportId = "chrome-active"): ViewportPayload {
  const visualVp = window.visualViewport;
  const width = window.innerWidth;
  const height = window.innerHeight;
  const zoomLevel = visualVp ? visualVp.scale : 1.0;
  return {
    width,
    height,
    device_pixel_ratio: window.devicePixelRatio || 1.0,
    zoom_level: zoomLevel > 0 ? zoomLevel : 1.0,
    scroll_x: window.scrollX,
    scroll_y: window.scrollY,
    viewport_id: viewportId,
  };
}

/**
 * Measure visible word bounding rectangles using the Range API in CSS viewport coordinates.
 * Parent-element culling skips offscreen paragraphs before calling Range.getBoundingClientRect().
 */
export function measureVisibleWordGeometry(
  domRefs: readonly WordDomRef[],
  viewportId = "chrome-active",
): WordGeometryPayload[] {
  if (domRefs.length === 0) {
    return [];
  }

  const vpHeight = window.innerHeight;
  const vpWidth = window.innerWidth;
  const margin = 40;
  const timestamp = performance.now() / 1000.0;
  const range = document.createRange();

  const parentVisibility = new Map<Node, boolean>();
  const rawMeasured: Array<{
    wordIndex: number;
    paragraphIndex: number;
    x: number;
    y: number;
    width: number;
    height: number;
  }> = [];

  for (const ref of domRefs) {
    const parent = ref.node.parentElement;
    if (parent !== null) {
      let maybeVisible = parentVisibility.get(parent);
      if (maybeVisible === undefined) {
        const pRect = parent.getBoundingClientRect();
        maybeVisible =
          pRect.width > 0 &&
          pRect.height > 0 &&
          pRect.bottom >= -margin &&
          pRect.top <= vpHeight + margin &&
          pRect.right >= -margin &&
          pRect.left <= vpWidth + margin;
        parentVisibility.set(parent, maybeVisible);
      }
      if (!maybeVisible) {
        continue;
      }
    }

    const nodeLength = ref.node.nodeValue?.length ?? 0;
    if (ref.endOffset > nodeLength) {
      continue;
    }

    try {
      range.setStart(ref.node, ref.startOffset);
      range.setEnd(ref.node, ref.endOffset);
      const rect = range.getBoundingClientRect();
      if (
        rect.width <= 0 ||
        rect.height <= 0 ||
        rect.bottom < 0 ||
        rect.top > vpHeight ||
        rect.right < 0 ||
        rect.left > vpWidth
      ) {
        continue;
      }
      rawMeasured.push({
        wordIndex: ref.wordIndex,
        paragraphIndex: ref.paragraphIndex,
        x: Math.round(rect.left * 10) / 10,
        y: Math.round(rect.top * 10) / 10,
        width: Math.round(rect.width * 10) / 10,
        height: Math.round(rect.height * 10) / 10,
      });
    } catch {
      // Skip nodes removed by dynamic DOM mutations until rescan completes
      continue;
    }
  }

  // Group into visual lines per paragraph by vertical center clustering
  const result: WordGeometryPayload[] = [];
  let lastParagraph = -1;
  let currentLine = 0;
  let currentLineMidY = 0;
  let currentLineTolerance = 10;

  for (const box of rawMeasured) {
    const midY = box.y + box.height * 0.5;
    if (box.paragraphIndex !== lastParagraph) {
      lastParagraph = box.paragraphIndex;
      currentLine = 0;
      currentLineMidY = midY;
      currentLineTolerance = Math.max(8, box.height * 0.65);
    } else if (Math.abs(midY - currentLineMidY) > currentLineTolerance) {
      currentLine += 1;
      currentLineMidY = midY;
      currentLineTolerance = Math.max(8, box.height * 0.65);
    }

    result.push({
      word_index: box.wordIndex,
      paragraph_index: box.paragraphIndex,
      line_index: currentLine,
      x: box.x,
      y: box.y,
      width: box.width,
      height: box.height,
      viewport_id: viewportId,
      timestamp,
    });
  }

  return result;
}
