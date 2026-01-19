import React, { useEffect, useMemo, useState } from "react";
import { cn } from "../lib/utils";

type FigmaIngestSnippetProps = {
  className?: string;
  startDelayMs?: number;
  typingSpeedMs?: number;
  baseLines?: string[];
  filledLines?: string[];
  placeholderLines?: string[];
};

function splitLineValue(line: string) {
  const colonIndex = line.indexOf(":");
  if (colonIndex !== -1) {
    let valueStart = colonIndex + 1;
    while (valueStart < line.length && line[valueStart] === " ") {
      valueStart += 1;
    }
    if (valueStart >= line.length) {
      return { hasValue: false, prefix: line, value: "", suffix: "" };
    }
    const valueEnd = line.length;
    return {
      hasValue: true,
      prefix: line.slice(0, valueStart),
      value: line.slice(valueStart, valueEnd),
      suffix: ""
    };
  }

  const firstQuote = line.indexOf("\"");
  if (firstQuote !== -1) {
    const secondQuote = line.indexOf("\"", firstQuote + 1);
    if (secondQuote !== -1) {
      return {
        hasValue: true,
        prefix: line.slice(0, firstQuote + 1),
        value: line.slice(firstQuote + 1, secondQuote),
        suffix: line.slice(secondQuote)
      };
    }
  }

  return { hasValue: false, prefix: line, value: "", suffix: "" };
}

type LineGroup = {
  startIndex: number;
  endIndex: number;
};

function getDepthDelta(line: string) {
  let delta = 0;
  let inString = false;
  for (let i = 0; i < line.length; i += 1) {
    const char = line[i];
    if (char === "\"" && (i === 0 || line[i - 1] !== "\\")) {
      inString = !inString;
      continue;
    }
    if (inString) continue;
    if (char === "{" || char === "[") delta += 1;
    if (char === "}" || char === "]") delta -= 1;
  }
  return delta;
}

function buildLineGroups(lines: string[]) {
  const groups: LineGroup[] = [];
  const lineGroupIndex = Array(lines.length).fill(-1);
  let depth = 0;
  let currentGroup: LineGroup | null = null;
  const topLevelKeyPattern = /^\s{2}"[^"]+"\s*:/;

  lines.forEach((line, index) => {
    const depthBefore = depth;
    const isTopLevelKey = depthBefore === 1 && topLevelKeyPattern.test(line);
    if (isTopLevelKey && !currentGroup) {
      currentGroup = { startIndex: index, endIndex: index };
    }
    if (currentGroup) {
      currentGroup.endIndex = index;
    }
    depth += getDepthDelta(line);
    if (currentGroup && depth === 1 && index >= currentGroup.startIndex) {
      groups.push(currentGroup);
      currentGroup = null;
    }
  });

  if (currentGroup) {
    groups.push(currentGroup);
  }

  groups.forEach((group, groupIndex) => {
    for (let i = group.startIndex; i <= group.endIndex; i += 1) {
      lineGroupIndex[i] = groupIndex;
    }
  });

  return { groups, lineGroupIndex };
}

const SCHEMA_VALUE_PLACEHOLDERS: Record<string, string> = {
  id: "#/$defs/IngestId",
  version: "string",
  source: "const figma_mcp",
  file_key: "string",
  file_name: "string",
  figma_url: "#/$defs/FigmaUrl",
  node_id: "string",
  name: "string",
  type: "string",
  is_target: "boolean",
  text: "string"
};

const SCHEMA_ARRAY_PLACEHOLDERS: Record<string, string> = {
  flows_affected_or_created: "#/$defs/Flow",
  pages_involved: "#/$defs/Page",
  components_created_or_modified: "#/$defs/Component",
  interaction_behavior_notes: "#/$defs/VerbatimNote",
  figma_urls: "#/$defs/FigmaUrl",
  hierarchy_path: "string"
};

function buildSchemaBaseLines(lines: string[]) {
  const replaceArrayValue = (line: string, placeholder: string) => {
    const colonIndex = line.indexOf(":");
    if (colonIndex === -1) return line;
    const arrayStart = line.indexOf("[", colonIndex);
    if (arrayStart === -1) return line;
    let depth = 0;
    let inString = false;
    for (let i = arrayStart; i < line.length; i += 1) {
      const char = line[i];
      if (char === "\"" && (i === 0 || line[i - 1] !== "\\")) {
        inString = !inString;
        continue;
      }
      if (inString) continue;
      if (char === "[") depth += 1;
      if (char === "]") {
        depth -= 1;
        if (depth === 0) {
          return (
            line.slice(0, arrayStart) +
            `["${placeholder}"]` +
            line.slice(i + 1)
          );
        }
      }
    }
    return line;
  };

  return lines.map((line) => {
    const trimmed = line.trim();
    const keyMatch = line.match(/"([^"]+)":/);
    if (keyMatch) {
      const key = keyMatch[1];
      const arrayPlaceholder = SCHEMA_ARRAY_PLACEHOLDERS[key];
      if (arrayPlaceholder) {
        const valueStart = trimmed.slice(trimmed.indexOf(":") + 1).trim();
        if (valueStart.startsWith("[")) {
          return replaceArrayValue(line, arrayPlaceholder);
        }
      }
      const valueStart = trimmed.slice(trimmed.indexOf(":") + 1).trim();
      if (valueStart.startsWith("{") || valueStart.startsWith("[")) {
        return line;
      }
      const placeholder = SCHEMA_VALUE_PLACEHOLDERS[key];
      if (!placeholder) return line;
      if (valueStart.startsWith("\"")) {
        return line.replace(/(:\s*)"[^"]*"/, `$1"${placeholder}"`);
      }
      return line.replace(/:\s*[^,]+/, `: "${placeholder}"`);
    }

    if (trimmed.startsWith("\"") && (trimmed.endsWith("\",") || trimmed.endsWith("\""))) {
      if (trimmed.includes("http://") || trimmed.includes("https://")) {
        return line.replace(/"[^"]*"/, "\"#/$defs/FigmaUrl\"");
      }
      return line.replace(/"[^"]*"/, "\"string\"");
    }

    return line;
  });
}

// First 104 lines from specs/highlights clusters/figma.ingest.datobueno-copy-2348-831.json
const DEFAULT_FILLED_LINES = [
  "{",
  "  \"meta\": {",
  "    \"id\": \"INGEST-FIGMA-2026-datobueno-copy-2348-831\",",
  "    \"version\": \"1.0.0\",",
  "    \"source\": \"figma_mcp\",",
  "    \"figma_file\": {",
  "      \"file_key\": \"TiiB4J0jb8ryPUrc3RG3cW\",",
  "      \"file_name\": \"_datobueno--Copy-\"",
  "    }",
  "  },",
  "  \"figma_urls\": [",
  "    \"https://www.figma.com/design/TiiB4J0jb8ryPUrc3RG3cW/_datobueno--Copy-?node-id=2348-831\"",
  "  ],",
  "  \"design_organization\": {",
  "    \"flows_affected_or_created\": [\"clusterCreation\", \"highlightsCreation\"],",
  "    \"pages_involved\": [\"clusterContentView\"],",
  "    \"components_created_or_modified\": [\"highlightsCluster\", \"highlight\"],",
  "    \"interaction_behavior_notes\": [",
  "      {",
  "        \"text\": \"Filters persist when moving highlights between spaces.\",",
  "        \"figma_ref\": {",
  "          \"node_id\": \"2348:831\",",
  "          \"name\": \"New view: clusterContentView\",",
  "          \"type\": \"FRAME\",",
  "          \"hierarchy_path\": [",
  "            \"New view: clusterContentView\"",
  "          ],",
  "          \"is_target\": true",
  "        }",
  "      }",
  "    ]",
  "  },",
  "  \"nodes\": [",
  "    {",
  "      \"node_id\": \"2348:831\",",
  "      \"name\": \"New view: clusterContentView\",",
  "      \"type\": \"FRAME\",",
  "      \"hierarchy_path\": [",
  "        \"New view: clusterContentView\"",
  "      ],",
  "      \"is_target\": true",
  "    },",
  "  ],",
  "  \"extracted_at\": \"2026-01-12T16:25:37Z\",",
  "  \"determinism\": {",
  "    \"ordering_rules\": [",
  "      \"Nodes sorted by hierarchy_path then node_id\",",
  "      \"Interaction behavior notes sorted by figma_ref.node_id\"",
  "    ],",
  "    \"prohibitions\": [",
  "      \"Do not summarize or rewrite annotation text\",",
  "      \"Do not infer endpoints not explicitly present in annotations\"",
  "    ]",
  "  }",
  "}",
];

const DEFAULT_BASE_LINES = buildSchemaBaseLines(DEFAULT_FILLED_LINES);

type LineToken = {
  baseLine: string;
  baseValue: string;
  basePrefix: string;
  baseSuffix: string;
  filledLine: string;
  filledValue: string;
  isAnimated: boolean;
};

export const FigmaIngestSnippet: React.FC<FigmaIngestSnippetProps> = ({
  className,
  startDelayMs = 500,
  typingSpeedMs = 14,
  baseLines,
  filledLines,
  placeholderLines
}) => {
  const [typedCount, setTypedCount] = useState(0);
  const [hasStarted, setHasStarted] = useState(false);
  const [isTyping, setIsTyping] = useState(false);
  const resolvedBaseLines = baseLines ?? placeholderLines ?? DEFAULT_BASE_LINES;
  const resolvedFilledLines = filledLines ?? DEFAULT_FILLED_LINES;

  const lineTokens = useMemo<LineToken[]>(() => {
    const count = Math.max(resolvedBaseLines.length, resolvedFilledLines.length);
    return Array.from({ length: count }, (_, index) => {
      const baseLine = resolvedBaseLines[index] ?? "";
      const filledLine = resolvedFilledLines[index] ?? baseLine;
      const baseParts = splitLineValue(baseLine);
      const filledParts = splitLineValue(filledLine);
      const isAnimated =
        baseParts.hasValue &&
        filledParts.hasValue &&
        baseParts.value !== filledParts.value;
      const result: LineToken = {
        baseLine,
        baseValue: baseParts.value,
        basePrefix: baseParts.prefix,
        baseSuffix: baseParts.suffix,
        filledLine,
        filledValue: filledParts.value,
        isAnimated,
      };
      return result;
    });
  }, [resolvedBaseLines, resolvedFilledLines]);

  const { groups, lineGroupIndex } = useMemo(() => buildLineGroups(resolvedBaseLines), [resolvedBaseLines]);

  const groupDurations = useMemo(
    () =>
      groups.map((group) => {
        let maxLength = 0;
        for (let i = group.startIndex; i <= group.endIndex; i += 1) {
          const token = lineTokens[i];
          if (token?.isAnimated) {
            maxLength = Math.max(maxLength, token.filledValue.length);
          }
        }
        return maxLength;
      }),
    [groups, lineTokens]
  );

  const groupOffsets = useMemo(() => {
    const offsets: number[] = [];
    let total = 0;
    groupDurations.forEach((duration, index) => {
      offsets[index] = total;
      total += duration;
    });
    return { offsets, total };
  }, [groupDurations]);

  const totalTypedLength = groupOffsets.total;

  const activeGroupIndex = useMemo(() => {
    if (!hasStarted || !isTyping || typedCount <= 0) return null;
    for (let index = 0; index < groupDurations.length; index += 1) {
      const duration = groupDurations[index];
      if (duration <= 0) continue;
      const start = groupOffsets.offsets[index] ?? 0;
      const end = start + duration;
      if (typedCount > start && typedCount <= end) {
        return index;
      }
    }
    return null;
  }, [groupDurations, groupOffsets.offsets, hasStarted, isTyping, typedCount]);

  const cursorLineIndex = useMemo(() => {
    if (activeGroupIndex === null) return -1;
    return lineTokens.findIndex(
      (token, index) => lineGroupIndex[index] === activeGroupIndex && token.isAnimated
    );
  }, [activeGroupIndex, lineGroupIndex, lineTokens]);

  const displayLines = useMemo(() => {
    return lineTokens.map((token, index) => {
      if (!hasStarted) {
        return token.baseLine;
      }
      if (!token.isAnimated) {
        return token.baseLine;
      }
      const groupIndex = lineGroupIndex[index] ?? -1;
      if (groupIndex === -1) {
        return token.baseLine;
      }
      const groupStart = groupOffsets.offsets[groupIndex] ?? 0;
      const localCount = typedCount - groupStart;
      if (localCount <= 0) {
        return token.baseLine;
      }
      const typedLength = Math.min(localCount, token.filledValue.length);
      return `${token.basePrefix}${token.filledValue.slice(0, typedLength)}${token.baseSuffix}`;
    });
  }, [groupOffsets.offsets, hasStarted, lineGroupIndex, lineTokens, typedCount]);

  useEffect(() => {
    setHasStarted(false);
    setTypedCount(0);
    setIsTyping(false);

    let intervalId: number | undefined;
    const timeoutId = window.setTimeout(() => {
      const prefersReducedMotion =
        typeof window !== "undefined" &&
        window.matchMedia &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;

      if (prefersReducedMotion) {
        setHasStarted(true);
        setTypedCount(totalTypedLength);
        return;
      }

      setHasStarted(true);
      setIsTyping(true);
      let index = 0;
      intervalId = window.setInterval(() => {
        index += 1;
        setTypedCount(index);
        if (index >= totalTypedLength) {
          window.clearInterval(intervalId);
          intervalId = undefined;
          setIsTyping(false);
        }
      }, typingSpeedMs);
    }, startDelayMs);

    return () => {
      window.clearTimeout(timeoutId);
      if (intervalId) {
        window.clearInterval(intervalId);
      }
    };
  }, [startDelayMs, totalTypedLength, typingSpeedMs]);

  const lineNumberWidth = useMemo(() => {
    const digits = String(displayLines.length || 1).length;
    return `${Math.max(2, digits)}ch`;
  }, [displayLines.length]);

  return (
    <div
      className={cn("text-[11px] leading-[16px] text-black", className)}
      style={{
        fontFamily: "IBM Plex Mono",
        ["--line-number-width" as unknown as string]: lineNumberWidth
      }}
    >
      {displayLines.map((line, index) => {
        const token = lineTokens[index];
        const groupIndex = lineGroupIndex[index] ?? -1;
        const groupStart = groupIndex === -1 ? 0 : (groupOffsets.offsets[groupIndex] ?? 0);
        const localCount = typedCount - groupStart;
        const isActive =
          isTyping &&
          activeGroupIndex === groupIndex &&
          !!token?.isAnimated &&
          localCount > 0 &&
          localCount <= token.filledValue.length;
        const isCursor = isActive && index === cursorLineIndex;
        return (
          <div
            key={index}
            className={cn(
              "grid items-start gap-[18px]"
            )}
            style={{ gridTemplateColumns: "var(--line-number-width) 1fr" }}
          >
            <div className="whitespace-nowrap text-right text-black/25">{index + 1}</div>
            <div className="relative isolate min-w-0 whitespace-pre-wrap break-words text-black">
              <span
                className={cn(
                  "pointer-events-none absolute inset-x-0 -inset-y-[1px] z-0 bg-[#d9d9d9] transition-opacity duration-200",
                  isActive ? "opacity-100" : "opacity-0"
                )}
              />
              <span className="relative z-10">
                {line}
                <span
                  className={cn(
                    "ml-0.5 inline-block h-[14px] w-[6px] translate-y-[2px] rounded-[1px] bg-black/70",
                    isCursor ? "animate-pulse" : "opacity-0"
                  )}
                />
              </span>
            </div>
          </div>
        );
      })}
    </div>
  );
};
