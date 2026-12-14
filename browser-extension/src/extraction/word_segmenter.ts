import type { ParagraphPayload, WordPayload } from "../shared/types";
import { shouldIgnoreElement } from "./article_extractor";

export interface WordDomRef {
  wordIndex: number;
  paragraphIndex: number;
  node: Text;
  startOffset: number;
  endOffset: number;
}

export interface SegmentedArticle {
  paragraphs: ParagraphPayload[];
  words: WordPayload[];
  domRefs: WordDomRef[];
}

const BLOCK_TAGS = new Set([
  "P",
  "H1",
  "H2",
  "H3",
  "H4",
  "H5",
  "H6",
  "LI",
  "BLOCKQUOTE",
  "PRE",
  "DT",
  "DD",
  "FIGCAPTION",
]);

export interface WordSpan {
  text: string;
  start: number;
  end: number;
}

/**
 * Unicode-aware word segmentation using Intl.Segmenter when available,
 * preserving accents, apostrophes, hyphens inside words, and non-Latin scripts.
 */
export function segmentUnicodeWords(text: string, locale = "en"): WordSpan[] {
  const spans: WordSpan[] = [];
  if (typeof Intl !== "undefined" && typeof Intl.Segmenter === "function") {
    const segmenter = new Intl.Segmenter(locale, { granularity: "word" });
    for (const seg of segmenter.segment(text)) {
      if (seg.isWordLike) {
        spans.push({
          text: seg.segment,
          start: seg.index,
          end: seg.index + seg.segment.length,
        });
      }
    }
    return spans;
  }

  const re = /[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu;
  let match: RegExpExecArray | null;
  while ((match = re.exec(text)) !== null) {
    spans.push({
      text: match[0],
      start: match.index,
      end: match.index + match[0].length,
    });
  }
  return spans;
}

function hasIgnoredAncestor(node: Node, root: HTMLElement): boolean {
  let current: Node | null = node.parentNode;
  while (current && current !== root) {
    if (current instanceof Element && shouldIgnoreElement(current)) {
      return true;
    }
    current = current.parentNode;
  }
  return false;
}

function collectParagraphBlocks(root: HTMLElement): HTMLElement[] {
  const rawBlocks = Array.from(root.querySelectorAll(Array.from(BLOCK_TAGS).join(","))).filter(
    (el): el is HTMLElement => el instanceof HTMLElement,
  );
  // Keep leaf-most block elements (e.g. avoid wrapping <li> and inner <p> twice)
  const blockSet = new Set(rawBlocks);
  const filtered = rawBlocks.filter((block) => {
    if (shouldIgnoreElement(block)) {
      return false;
    }
    for (const child of Array.from(block.querySelectorAll("*"))) {
      if (child instanceof HTMLElement && blockSet.has(child)) {
        return false;
      }
    }
    return (block.textContent ?? "").trim().length > 0;
  });

  if (filtered.length > 0) {
    return filtered;
  }
  return [root];
}

export function extractSegmentedArticle(root: HTMLElement, locale?: string): SegmentedArticle {
  const blocks = collectParagraphBlocks(root);
  const paragraphs: ParagraphPayload[] = [];
  const words: WordPayload[] = [];
  const domRefs: WordDomRef[] = [];

  const lang = locale ?? (document.documentElement.lang || navigator.language || "en");
  let nextWordIndex = 0;
  let nextParagraphIndex = 0;

  for (const block of blocks) {
    const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
    const blockWordStart = nextWordIndex;
    const textParts: string[] = [];
    let paragraphOffset = 0;

    let currentNode = walker.nextNode();
    while (currentNode !== null) {
      const textNode = currentNode as Text;
      const rawValue = textNode.nodeValue ?? "";
      if (rawValue.trim().length > 0 && !hasIgnoredAncestor(textNode, block)) {
        const spans = segmentUnicodeWords(rawValue, lang);
        for (const span of spans) {
          const wordIndex = nextWordIndex++;
          words.push({
            word_index: wordIndex,
            paragraph_index: nextParagraphIndex,
            text: span.text,
            start_offset: paragraphOffset + span.start,
            end_offset: paragraphOffset + span.end,
          });
          domRefs.push({
            wordIndex,
            paragraphIndex: nextParagraphIndex,
            node: textNode,
            startOffset: span.start,
            endOffset: span.end,
          });
        }
        textParts.push(rawValue);
        paragraphOffset += rawValue.length;
      }
      currentNode = walker.nextNode();
    }

    if (nextWordIndex > blockWordStart) {
      const normalizedText = textParts.join("").replace(/\s+/g, " ").trim();
      paragraphs.push({
        paragraph_index: nextParagraphIndex,
        text: normalizedText,
        starting_word_index: blockWordStart,
        ending_word_index: nextWordIndex - 1,
      });
      nextParagraphIndex += 1;
    }
  }

  return { paragraphs, words, domRefs };
}
