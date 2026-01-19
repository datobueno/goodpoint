import type { CSSProperties } from "react";

export type HighlightSegment = { type: "text" | "highlight"; content: string };

export const normalizeForMatch = (value: string) => {
  let result = "";
  let pendingSpace = false;
  for (let i = 0; i < value.length; i += 1) {
    const ch = value[i];
    if (/\s/.test(ch)) {
      if (pendingSpace) continue;
      result += " ";
      pendingSpace = true;
      continue;
    }
    pendingSpace = false;
    result += ch.toLowerCase();
  }
  return result;
};

export const buildNormalizedIndexMap = (value: string) => {
  let normalized = "";
  const indexMap: number[] = [];
  let pendingSpace = false;
  for (let i = 0; i < value.length; i += 1) {
    const ch = value[i];
    if (/\s/.test(ch)) {
      if (pendingSpace) continue;
      normalized += " ";
      indexMap.push(i);
      pendingSpace = true;
      continue;
    }
    pendingSpace = false;
    const lower = ch.toLowerCase();
    normalized += lower;
    for (let j = 0; j < lower.length; j += 1) {
      indexMap.push(i);
    }
  }
  return { normalized, indexMap };
};

export const findMatchInNormalized = (
  normalizedText: string,
  indexMap: number[],
  normalizedQuery: string,
  startAt: number
) => {
  if (!normalizedQuery) return null;
  const normIndex = normalizedText.indexOf(normalizedQuery, startAt);
  if (normIndex === -1) return null;
  const normEnd = normIndex + normalizedQuery.length - 1;
  const start = indexMap[normIndex];
  const end = indexMap[normEnd];
  if (start === undefined || end === undefined) return null;
  return { start, end, normStart: normIndex, normEnd };
};

const resolveHighlightParts = (highlightText?: string, highlightParts?: string[]) => {
  if (highlightParts && highlightParts.length > 1) return highlightParts;
  if (highlightText && highlightText.includes("[...]")) {
    const parts = highlightText
      .split("[...]")
      .map((part) => part.trim())
      .filter(Boolean);
    return parts.length > 1 ? parts : null;
  }
  return null;
};

export const buildHighlightStyle = (color: string): CSSProperties => ({
  backgroundImage: `linear-gradient(${color}, ${color})`,
  backgroundRepeat: "no-repeat",
  backgroundSize: "100% calc(1em + 4px)",
  backgroundPosition: "0 calc(50% + 0.2em - 2px)",
  boxDecorationBreak: "clone",
  WebkitBoxDecorationBreak: "clone"
});

const toRgba = (color: string, alpha: number) => {
  if (!color) return color;
  const trimmed = color.trim();
  if (trimmed.startsWith("rgb") || trimmed.startsWith("hsl")) return trimmed;
  const hex = trimmed.startsWith("#") ? trimmed.slice(1) : trimmed;
  if (hex.length !== 3 && hex.length !== 6) return color;
  const normalized =
    hex.length === 3
      ? hex
          .split("")
          .map((char) => char + char)
          .join("")
      : hex;
  const red = parseInt(normalized.slice(0, 2), 16);
  const green = parseInt(normalized.slice(2, 4), 16);
  const blue = parseInt(normalized.slice(4, 6), 16);
  return `rgba(${red}, ${green}, ${blue}, ${alpha})`;
};

export const buildUnderlineHighlightStyle = (
  color: string,
  thickness = 28
): CSSProperties => ({
  textDecorationLine: "underline",
  textDecorationColor: toRgba(color, 0.5),
  textDecorationThickness: `${thickness}px`,
  textDecorationSkipInk: "none",
  textUnderlineOffset: `-${thickness - 8}px` // Bajado 4px más (de -24px a -20px)
});

export const buildHighlightSegments = (
  excerpt: string,
  highlightText?: string,
  highlightParts?: string[]
): HighlightSegment[] => {
  if (!excerpt) return [];

  const parts = resolveHighlightParts(highlightText, highlightParts);
  if (parts && parts.length > 1) {
    const { normalized, indexMap } = buildNormalizedIndexMap(excerpt);
    const segments: HighlightSegment[] = [];
    let currentOrigPos = 0;
    let currentNormPos = 0;

    parts.forEach((part, idx) => {
      const searchPart = normalizeForMatch(part);
      const match = findMatchInNormalized(normalized, indexMap, searchPart, currentNormPos);
      if (!match) return;

      if (match.start > currentOrigPos) {
        segments.push({
          type: "text",
          content: excerpt.slice(currentOrigPos, match.start)
        });
      }

      segments.push({
        type: "highlight",
        content: excerpt.slice(match.start, match.end + 1)
      });

      currentOrigPos = match.end + 1;
      currentNormPos = match.normEnd + 1;

      if (idx < parts.length - 1) {
        const nextPart = normalizeForMatch(parts[idx + 1]);
        const nextMatch = findMatchInNormalized(normalized, indexMap, nextPart, currentNormPos);
        if (nextMatch && nextMatch.start > currentOrigPos) {
          segments.push({
            type: "text",
            content: excerpt.slice(currentOrigPos, nextMatch.start)
          });
          currentOrigPos = nextMatch.start;
          currentNormPos = nextMatch.normStart;
        }
      }
    });

    if (currentOrigPos < excerpt.length) {
      segments.push({
        type: "text",
        content: excerpt.slice(currentOrigPos)
      });
    }

    if (segments.length > 0) return segments;
  }

  if (!highlightText) {
    return [{ type: "text", content: excerpt }];
  }

  const { normalized, indexMap } = buildNormalizedIndexMap(excerpt);
  const highlightNorm = normalizeForMatch(highlightText);
  const match = findMatchInNormalized(normalized, indexMap, highlightNorm, 0);

  if (!match) {
    return [{ type: "text", content: excerpt }];
  }

  return [
    { type: "text", content: excerpt.slice(0, match.start) },
    { type: "highlight", content: excerpt.slice(match.start, match.end + 1) },
    { type: "text", content: excerpt.slice(match.end + 1) }
  ];
};
