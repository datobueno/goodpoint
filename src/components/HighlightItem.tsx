import React, { useMemo, useState } from "react";
import { cn } from "../lib/utils";
import { mapColorToHex } from "../lib/colorMap";
import { Slide } from "../types";
import { buildHighlightSegments, buildUnderlineHighlightStyle } from "../lib/highlightSegments";
import { Checkbox } from "./ui/checkbox";
import { ColorPickerFilter } from "./ColorPickerFilter";

type HighlightItemProps = {
  highlight: Slide;
  variant?: "default" | "card" | "list";
  isActive?: boolean;
  isHovered?: boolean;
  isDragging?: boolean;
  isDropTarget?: boolean;
  isPreview?: boolean;
  forceHover?: boolean;
  dragPreviewHighlight?: Slide | null;
  onSelect?: () => void;
  onToggleSelect?: () => void;
  onDragStart?: (event: React.DragEvent<HTMLDivElement>) => void;
  onDragEnd?: () => void;
  onDragOverHighlight?: () => void;
  onDragLeaveHighlight?: () => void;
  onDropOnHighlight?: () => void;
  onHoverChange?: (isHovered: boolean) => void;
  onRegisterRef?: (node: HTMLDivElement | null) => void;
  className?: string;
  children?: React.ReactNode;
  
  // Color picker props
  onHighlightColorChange?: (newColor: string) => void;
  documentColors?: string[];
  systemColors?: string[];
};

type MiniHighlightGhostProps = {
  highlight: Slide;
  className?: string;
};

const MiniHighlightGhost: React.FC<MiniHighlightGhostProps> = ({ highlight, className }) => {
  const label = useMemo(() => {
    const page = typeof highlight.page === "number" ? String(highlight.page).padStart(2, "0") : "??";
    const line = typeof highlight.lineStart === "number" ? highlight.lineStart : "?";
    return `${page}.${line}`;
  }, [highlight.lineStart, highlight.page]);

  const excerpt = highlight.embedding_text || highlight.title || "";
  const segments = useMemo(
    () => buildHighlightSegments(excerpt, highlight.title, highlight.highlight_parts),
    [excerpt, highlight.highlight_parts, highlight.title]
  );
  const highlightColor = highlight.color_hex || mapColorToHex(highlight.sourceTerm || "");
  const highlightStyle = buildUnderlineHighlightStyle(highlightColor, 12);

  return (
    <div
      className={cn(
        "pointer-events-none absolute rounded-[2px] border-[0.5px] border-[#d9d9d9] bg-white p-[8px] shadow-[0px_5px_7.5px_-1.5px_rgba(0,0,0,0.1),0px_2px_3px_-2px_rgba(0,0,0,0.1)]",
        className
      )}
    >
      <div className="flex flex-col gap-[8px]">
        <div
          className="text-[6px] font-medium leading-[8px] text-black"
          style={{ fontFamily: "IBM Plex Sans" }}
        >
          {label}
        </div>
        <p className="font-serif text-[9px] leading-[13.5px] text-black">
          {segments.length === 0 ? (
            <span className="text-[#919191]">{excerpt}</span>
          ) : (
            segments.map((segment, idx) =>
              segment.type === "highlight" ? (
                <span
                  key={`ghost-hl-${idx}`}
                  className="relative px-0.5 text-black leading-[15px]"
                  style={highlightStyle}
                >
                  {segment.content}
                </span>
              ) : (
                <span key={`ghost-txt-${idx}`} className="text-[#919191]">
                  {segment.content}
                </span>
              )
            )
          )}
        </p>
      </div>
    </div>
  );
};

export const HighlightItem: React.FC<HighlightItemProps> = ({
  highlight,
  variant = "default",
  isActive = false,
  isHovered = false,
  isDragging = false,
  isDropTarget = false,
  isPreview = false,
  forceHover = false,
  dragPreviewHighlight,
  onSelect,
  onToggleSelect,
  onDragStart,
  onDragEnd,
  onDragOverHighlight,
  onDragLeaveHighlight,
  onDropOnHighlight,
  onHoverChange,
  onRegisterRef,
  onHighlightColorChange,
  documentColors = [],
  systemColors = [],
  className,
  children
}) => {
  const [internalHover, setInternalHover] = useState(false);
  const [showColorPicker, setShowColorPicker] = useState(false);
  const [highlightHover, setHighlightHover] = useState(false); // Hover sobre el texto resaltado
  const effectiveHover = forceHover || isHovered || internalHover;
  
  // Función para oscurecer un color hex 10%
  const darkenColor = (hex: string, percent: number = 10): string => {
    const num = parseInt(hex.replace("#", ""), 16);
    const r = Math.max(0, Math.floor((num >> 16) * (1 - percent / 100)));
    const g = Math.max(0, Math.floor(((num >> 8) & 0x00FF) * (1 - percent / 100)));
    const b = Math.max(0, Math.floor((num & 0x0000FF) * (1 - percent / 100)));
    return "#" + ((r << 16) | (g << 8) | b).toString(16).padStart(6, "0");
  };
  
  const label = useMemo(() => {
    const page = typeof highlight.page === "number" ? String(highlight.page).padStart(2, "0") : "??";
    const line = typeof highlight.lineStart === "number" ? highlight.lineStart : "?";
    return `${page}.${line}`;
  }, [highlight.lineStart, highlight.page]);
  
  const sourceTitle = useMemo(() => {
    const source = (highlight.article || highlight.pdf_hash || "").trim();
    return source || label || "Sin fuente";
  }, [highlight.article, highlight.pdf_hash, label]);

  const excerpt = highlight.embedding_text || highlight.title || "";
  const segments = useMemo(
    () => buildHighlightSegments(excerpt, highlight.title, highlight.highlight_parts),
    [excerpt, highlight.highlight_parts, highlight.title]
  );

  const highlightColor = highlight.color_hex || mapColorToHex(highlight.sourceTerm || "");
  const highlightColorHover = darkenColor(highlightColor, 10); // Color oscurecido 10%
  const highlightStyle = buildUnderlineHighlightStyle(highlightHover ? highlightColorHover : highlightColor);
  const isInteractive = !isPreview && Boolean(onSelect || onDragStart || onDropOnHighlight);
  const showCheckbox = Boolean(isActive || effectiveHover) && Boolean(onToggleSelect);
  
  // Variant-specific styling
  const isListVariant = variant === "list";
  const isCardVariant = variant === "card";
  const isDefaultVariant = variant === "default";
  
  // Background styling - ONLY for active state, NOT for hover or selected
  const activeClass = isListVariant
    ? isActive
      ? "bg-[#f3f3f3]"
      : ""
    : isCardVariant
      ? isActive || isDropTarget
        ? "border-black"
        : ""
      : isDefaultVariant
        ? isActive
          ? "bg-[#f3f3f3]"
          : ""
        : "";

  const containerClass = isListVariant
    ? "rounded-[4px] px-[16px] py-[16px]"
    : isCardVariant
      ? "h-[192px] rounded-[4px] border border-[#d9d9d9] bg-white px-[16px] py-[16px]"
      : "rounded-[4px] p-[16px]"; // default

  return (
    <div
      ref={onRegisterRef}
      draggable={!isPreview && Boolean(onDragStart)}
      onMouseEnter={() => {
        setInternalHover(true);
        onHoverChange?.(true);
      }}
      onMouseLeave={() => {
        setInternalHover(false);
        onHoverChange?.(false);
      }}
      onDragStart={onDragStart}
      onDragEnd={onDragEnd}
      onDragOver={(event) => {
        if (!onDragOverHighlight && !onDropOnHighlight) return;
        event.preventDefault();
        event.stopPropagation();
        onDragOverHighlight?.();
      }}
      onDragLeave={(event) => {
        if (!onDragLeaveHighlight) return;
        event.stopPropagation();
        onDragLeaveHighlight();
      }}
      onDrop={(event) => {
        if (!onDropOnHighlight) return;
        event.preventDefault();
        event.stopPropagation();
        onDropOnHighlight();
      }}
      onClick={() => {
        // Click en cualquier parte del item togglea la selección
        if (onToggleSelect) {
          onToggleSelect();
        }
        // También llamar onSelect para navegación/scroll
        onSelect?.();
      }}
      role={isInteractive ? "button" : undefined}
      tabIndex={isInteractive ? 0 : undefined}
      onKeyDown={(event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          if (onToggleSelect) {
            onToggleSelect();
            return;
          }
          onSelect?.();
        }
      }}
      style={{
        // Ocultar el item mientras se arrastra
        opacity: isDragging ? 0 : 1,
      }}
      className={cn(
        "relative flex w-full flex-col text-left transition-[shadow,opacity] duration-[180ms] ease-in-out",
        containerClass,
        activeClass,
        isDragging &&
          "cursor-grabbing shadow-[0px_10px_15px_-3px_rgba(0,0,0,0.1),0px_4px_6px_-4px_rgba(0,0,0,0.1)]",
        isInteractive && "cursor-grab",
        isPreview && "select-none shadow-[0_1px_3px_rgba(0,0,0,0.1)]",
        className
      )}
    >
      {isDropTarget && dragPreviewHighlight && (
        <MiniHighlightGhost
          highlight={dragPreviewHighlight}
          className="left-[195px] top-[48.5px] w-[195.5px]"
        />
      )}
      <div className="flex items-center justify-between text-[12px] font-medium leading-[16px] text-black">
        <span
          className="block min-w-0 truncate"
          style={{ fontFamily: "IBM Plex Sans" }}
        >
          {sourceTitle}
        </span>
        {showCheckbox && (
          <Checkbox
            checked={isActive}
            disabled={!onToggleSelect}
            onCheckedChange={() => {}} // No hacer nada, el onClick del padre lo maneja
            aria-label="Select highlight"
          />
        )}
        {!showCheckbox && children}
      </div>
      <p className={cn(
        "mt-[16px] font-serif text-[18px] leading-[27px] text-black",
        isCardVariant && "overflow-hidden"
      )}>
        {segments.length === 0 ? (
          <span className="text-[#919191]">{excerpt}</span>
        ) : (
          segments.map((segment, idx) =>
            segment.type === "highlight" ? (
              <span
                key={`hl-${idx}`}
                className="relative px-0.5 text-black leading-[30px] cursor-pointer transition-all duration-150"
                style={highlightStyle}
                onMouseEnter={() => setHighlightHover(true)}
                onMouseLeave={() => setHighlightHover(false)}
                onClick={(e) => {
                  e.stopPropagation();
                  if (onHighlightColorChange) {
                    setShowColorPicker(prev => !prev);
                  }
                }}
              >
                {segment.content}
              </span>
            ) : (
              <span key={`txt-${idx}`} className="text-[#919191]">
                {segment.content}
              </span>
            )
          )
        )}
      </p>
      
      {/* Color Picker */}
      {showColorPicker && onHighlightColorChange && (
        <div className="mt-4" onClick={(e) => e.stopPropagation()}>
          <ColorPickerFilter
            documentColors={documentColors}
            systemColors={systemColors}
            selectedColor={highlightColor}
            onSelectColor={(color) => {
              onHighlightColorChange(color);
              setShowColorPicker(false);
            }}
          />
        </div>
      )}
    </div>
  );
};

export default HighlightItem;
