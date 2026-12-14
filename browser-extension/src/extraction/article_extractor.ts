/**
 * Article container detection with strict filtering of chrome/navigation/ads.
 *
 * Extraction priority:
 * 1. Explicit user-selected DOM element (manual fallback)
 * 2. Semantic <article> element (highest-scoring if multiple)
 * 3. Suitable <main> element
 * 4. Density-scored candidate block container
 */

export type ExtractionStrategy = "manual" | "article" | "main" | "scored_container" | "none";

export interface ArticleDetectionResult {
  root: HTMLElement | null;
  strategy: ExtractionStrategy;
  title: string;
}

const EXCLUDED_TAG_NAMES = new Set([
  "NAV",
  "ASIDE",
  "FOOTER",
  "HEADER",
  "SCRIPT",
  "STYLE",
  "NOSCRIPT",
  "TEMPLATE",
  "SVG",
  "BUTTON",
  "FORM",
  "INPUT",
  "SELECT",
  "TEXTAREA",
  "DIALOG",
]);

const EXCLUDED_ROLES = new Set([
  "navigation",
  "banner",
  "complementary",
  "contentinfo",
  "dialog",
  "menu",
  "menubar",
  "toolbar",
  "search",
]);

const NOISE_CLASS_OR_ID_RE =
  /\b(nav|navbar|sidebar|side-bar|footer|header|menu|breadcrumb|cookie|consent|banner|promo|advert|ad-slot|adsbox|sponsor|social|share|related|recommend|comment|popup|modal|newsletter|subscribe)\b/i;

export function isElementVisible(el: Element): boolean {
  if (!(el instanceof HTMLElement)) {
    return true;
  }
  if (el.hidden || el.getAttribute("aria-hidden") === "true") {
    return false;
  }
  const style = window.getComputedStyle(el);
  if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") {
    return false;
  }
  return el.getClientRects().length > 0;
}

export function shouldIgnoreElement(el: Element): boolean {
  if (EXCLUDED_TAG_NAMES.has(el.tagName)) {
    return true;
  }
  const role = el.getAttribute("role");
  if (role && EXCLUDED_ROLES.has(role.toLowerCase())) {
    return true;
  }
  if (el.id === "rt-calibration-overlay" || el.id === "rt-manual-selector-banner") {
    return true;
  }
  const marker = `${el.id} ${typeof el.className === "string" ? el.className : ""}`;
  if (NOISE_CLASS_OR_ID_RE.test(marker)) {
    // Do not accidentally exclude <article> or <main> just because of a child class
    if (el.tagName !== "ARTICLE" && el.tagName !== "MAIN") {
      return true;
    }
  }
  return !isElementVisible(el);
}

function scoreContainer(el: HTMLElement): number {
  if (shouldIgnoreElement(el)) {
    return -1;
  }
  const paragraphs = Array.from(el.querySelectorAll("p, h1, h2, h3, li"));
  let textChars = 0;
  let linkChars = 0;

  for (const p of paragraphs) {
    if (shouldIgnoreElement(p)) {
      continue;
    }
    const len = (p.textContent ?? "").trim().length;
    textChars += len;
  }

  if (textChars < 120) {
    // Fallback to direct text content if article uses minimal <p> markup
    textChars = Math.max(textChars, (el.innerText ?? "").trim().length);
  }
  if (textChars < 80) {
    return -1;
  }

  const links = Array.from(el.querySelectorAll("a"));
  for (const a of links) {
    linkChars += (a.textContent ?? "").trim().length;
  }
  const linkDensity = textChars > 0 ? linkChars / textChars : 1;
  if (linkDensity > 0.6) {
    return -1;
  }
  return textChars * (1 - linkDensity * 0.75);
}

export function extractArticleTitle(doc: Document, root: HTMLElement | null): string {
  if (root) {
    const h1 = root.querySelector("h1");
    if (h1 && (h1.textContent ?? "").trim().length > 2) {
      return (h1.textContent ?? "").trim();
    }
  }
  const pageH1 = doc.querySelector("main h1, article h1, h1");
  if (pageH1 && (pageH1.textContent ?? "").trim().length > 2) {
    return (pageH1.textContent ?? "").trim();
  }
  const ogTitle = doc.querySelector('meta[property="og:title"]')?.getAttribute("content");
  if (ogTitle && ogTitle.trim().length > 0) {
    return ogTitle.trim();
  }
  return doc.title.trim() || "Untitled Article";
}

export function detectArticleContainer(
  doc: Document,
  manualRoot: HTMLElement | null = null,
): ArticleDetectionResult {
  if (manualRoot && doc.contains(manualRoot)) {
    return {
      root: manualRoot,
      strategy: "manual",
      title: extractArticleTitle(doc, manualRoot),
    };
  }

  // 1. Semantic <article>
  const articles = Array.from(doc.querySelectorAll("article")).filter(
    (el): el is HTMLElement => el instanceof HTMLElement,
  );
  let bestArticle: HTMLElement | null = null;
  let bestArticleScore = -1;
  for (const el of articles) {
    const sc = scoreContainer(el);
    if (sc > bestArticleScore) {
      bestArticleScore = sc;
      bestArticle = el;
    }
  }
  if (bestArticle !== null && bestArticleScore > 120) {
    return {
      root: bestArticle,
      strategy: "article",
      title: extractArticleTitle(doc, bestArticle),
    };
  }

  // 2. Suitable <main>
  const mains = Array.from(doc.querySelectorAll("main, [role='main']")).filter(
    (el): el is HTMLElement => el instanceof HTMLElement,
  );
  let bestMain: HTMLElement | null = null;
  let bestMainScore = -1;
  for (const el of mains) {
    const sc = scoreContainer(el);
    if (sc > bestMainScore) {
      bestMainScore = sc;
      bestMain = el;
    }
  }
  if (bestMain !== null && bestMainScore > 120) {
    return {
      root: bestMain,
      strategy: "main",
      title: extractArticleTitle(doc, bestMain),
    };
  }

  // 3. Scored content container
  const candidates = Array.from(
    doc.querySelectorAll("section, div"),
  ).filter((el): el is HTMLElement => el instanceof HTMLElement);
  let bestContainer: HTMLElement | null = null;
  let bestContainerScore = -1;
  for (const el of candidates) {
    if (el.querySelectorAll("p").length < 2) {
      continue;
    }
    const sc = scoreContainer(el);
    if (sc > bestContainerScore) {
      bestContainerScore = sc;
      bestContainer = el;
    }
  }
  if (bestContainer !== null && bestContainerScore > 200) {
    return {
      root: bestContainer,
      strategy: "scored_container",
      title: extractArticleTitle(doc, bestContainer),
    };
  }

  return {
    root: null,
    strategy: "none",
    title: extractArticleTitle(doc, null),
  };
}
