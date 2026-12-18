// Spacing-system exploration variant for Storybook comparison only — not wired into the app.
// Identical to HighlightCard.tsx except it renders HighlightMatchesCardSpacingV2.
import React, { useMemo } from "react";
import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { cn } from "../../lib/utils";
import { Slide } from "../../types";
import { HighlightMatchesCardSpacingV2 } from "./HighlightMatchesCardSpacingV2";
import { mapColorToHex } from "../../lib/colorMap";

type HighlightCardSpacingV2Props = {
  slide: Slide;
  index: number;
  onDelete: (id: string) => void;
  onUpdateTitle: (id: string, title: string) => void;
  onUpdateColor: (id: string, color: string) => void;
  onUpdateColorHex?: (id: string, colorHex: string) => void;
  onMagicClick?: (slide: Slide) => void;
  onActivate?: (index: number) => void;
  magicStatus?: {
    state: "idle" | "loading" | "success" | "error" | "abort";
    message?: string;
    description?: string;
    highlights?: { id: string; text: string; color: string; score?: number }[];
    definitions?: { id: string; text: string; color: string; score?: number }[];
    examples?: { id: string; text: string; color: string; score?: number }[];
    status_definitions?: "assigned" | "empty";
    status_examples?: "assigned" | "empty";
  };
  documentColors?: string[];
  systemColors?: string[];
  isActive?: boolean;
  onRegisterRef?: (index: number, element: HTMLDivElement | null) => void;
  onRegisterToggle?: (index: number, callback: (() => void) | null) => void;
  onRegisterCollapse?: (index: number, callback: (() => void) | null) => void;
};

export const HighlightCardSpacingV2: React.FC<HighlightCardSpacingV2Props> = ({
  slide,
  index,
  onMagicClick,
  onUpdateColorHex,
  onActivate,
  onRegisterRef,
  onRegisterToggle,
  onRegisterCollapse,
  magicStatus,
  documentColors = [],
  systemColors = [],
  isActive = false
}) => {
  const { setNodeRef, transform, transition, isDragging } = useSortable({ id: slide.id });
  const isLoading = magicStatus?.state === "loading";
  const containerRef = React.useRef<HTMLDivElement>(null);
  const [isExpanded, setIsExpanded] = React.useState(false);

  const handleToggleExpand = React.useCallback(() => {
    setIsExpanded((prev) => !prev);
  }, []);

  const handleCollapse = React.useCallback(() => {
    if (isExpanded) {
      setIsExpanded(false);
    }
  }, [isExpanded]);

  React.useEffect(() => {
    if (onRegisterRef && containerRef.current) {
      onRegisterRef(index, containerRef.current);
    }
    return () => {
      if (onRegisterRef) {
        onRegisterRef(index, null);
      }
    };
  }, [index, onRegisterRef]);

  React.useEffect(() => {
    if (onRegisterToggle) {
      onRegisterToggle(index, handleToggleExpand);
    }
    return () => {
      if (onRegisterToggle) {
        onRegisterToggle(index, null);
      }
    };
  }, [index, onRegisterToggle, handleToggleExpand]);

  React.useEffect(() => {
    if (onRegisterCollapse) {
      onRegisterCollapse(index, handleCollapse);
    }
    return () => {
      if (onRegisterCollapse) {
        onRegisterCollapse(index, null);
      }
    };
  }, [index, onRegisterCollapse, handleCollapse]);

  const setRefs = React.useCallback(
    (node: HTMLDivElement | null) => {
      if (node) {
        (containerRef as React.MutableRefObject<HTMLDivElement | null>).current = node;
      }
      setNodeRef(node);
    },
    [setNodeRef]
  );

  const style = {
    transform: CSS.Transform.toString(transform),
    transition
  };

  const label = useMemo(() => {
    const page = typeof slide.page === "number" ? String(slide.page).padStart(2, "0") : "??";
    const line = typeof slide.lineStart === "number" ? slide.lineStart : "?";
    return `${page}.${line}`;
  }, [slide.page, slide.lineStart]);

  const title = slide.article || "Sin artículo";
  const excerpt = slide.embedding_text || slide.title;
  const highlightText = slide.title;
  const highlightParts = slide.highlight_parts;
  const colorHex = slide.color_hex || mapColorToHex(slide.sourceTerm) || "#2ae600";
  const clusterLabel = slide.clusterName || slide.clusterId;
  const clusterColor = slide.clusterColor ? mapColorToHex(slide.clusterColor) : colorHex;

  const matches = useMemo(() => {
    const result: Array<{ id: string; prefix: string; text: string; source: string }> = [];

    if (magicStatus?.definitions) {
      magicStatus.definitions.forEach((def) => {
        result.push({
          id: def.id,
          prefix: "[DEF]",
          text: `${def.text} ${def.score !== undefined ? `(${(def.score * 100).toFixed(0)}%)` : ""}`,
          source: slide.article || "Sin fuente"
        });
      });
    }

    if (magicStatus?.examples) {
      magicStatus.examples.forEach((ex) => {
        result.push({
          id: ex.id,
          prefix: "[EJ]",
          text: `${ex.text} ${ex.score !== undefined ? `(${(ex.score * 100).toFixed(0)}%)` : ""}`,
          source: slide.article || "Sin fuente"
        });
      });
    }

    return result;
  }, [magicStatus?.definitions, magicStatus?.examples, slide.article]);

  const handleColorChange = (newColor: string) => {
    if (onUpdateColorHex) {
      onUpdateColorHex(slide.id, newColor);
    }
  };

  const handleClick = () => {
    if (onActivate && !isDragging) {
      onActivate(index);
    }
  };

  return (
    <div
      ref={setRefs}
      style={style}
      onClick={handleClick}
      className={cn("transition-all duration-200 ease-out", isDragging && "opacity-60")}
    >
      {clusterLabel && (
        <div className="mb-2 inline-flex items-center gap-2 rounded-full border border-black/10 bg-white px-2 py-1">
          <span
            className="h-2 w-2 rounded-full"
            style={{ backgroundColor: clusterColor }}
            aria-hidden="true"
          />
          <span
            className="text-[10px] font-medium uppercase tracking-[0.12em] text-black/70"
            style={{ fontFamily: "IBM Plex Sans" }}
          >
            {clusterLabel}
          </span>
        </div>
      )}
      <HighlightMatchesCardSpacingV2
        label={label}
        title={title}
        excerpt={excerpt}
        highlightText={highlightText}
        highlightParts={highlightParts}
        matches={matches}
        matchLabel={
          magicStatus
            ? `${(magicStatus.definitions?.length || 0) + (magicStatus.examples?.length || 0)} quotes matched`
            : undefined
        }
        onMagicClick={onMagicClick ? () => onMagicClick(slide) : undefined}
        isLoading={isLoading}
        initialExpanded={false}
        highlightColor={colorHex}
        onHighlightColorChange={onUpdateColorHex ? handleColorChange : undefined}
        onToggle={handleToggleExpand}
        documentColors={documentColors}
        systemColors={systemColors}
        isActive={isActive}
        isParagraphStart={slide.isParagraphStart}
      />
    </div>
  );
};

export default HighlightCardSpacingV2;
