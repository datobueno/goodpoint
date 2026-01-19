import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { cn } from "../lib/utils";
import { DocumentColorsFilter } from "./DocumentColorsFilter";
import { mapColorToHex } from "../lib/colorMap";

type QuoteMatch = {
  id: string;
  prefix: string;
  text: string;
  source: string;
};

type HighlightMatchesCardProps = {
  className?: string;
  label?: string;
  title?: string;
  excerpt?: string;
  highlightText?: string;
  highlightParts?: string[];
  highlightRange?: [number, number];
  matches?: QuoteMatch[];
  initialExpanded?: boolean;
  muted?: boolean;
  matchLabel?: string;
  highlightColor?: string;
  onHighlightColorChange?: (color: string) => void;
  onToggle?: () => void;
  documentColors?: string[];
  systemColors?: string[];
  isActive?: boolean;
  isHovered?: boolean;
  onMagicClick?: () => void;
  isLoading?: boolean;
  isParagraphStart?: boolean;
  onOpenSource?: () => void;
  onActivate?: () => void;
  onRegisterRef?: (el: HTMLElement | null) => void;
  onRegisterToggle?: (cb: (() => void) | null) => void;
  onRegisterCollapse?: (cb: (() => void) | null) => void;
  onRegisterMagic?: (cb: (() => void) | null) => void;
};
const DEFAULT_MATCHES: QuoteMatch[] = [
  {
    id: "match-1",
    prefix: "[03.5]",
    text: "Modern AI extends linguistic mimicry into the realm of emotion through [...] (\"That sounds frustrating!\"),",
    source: "1_Ghosh and Ghosh - Who am AI Deconstructing Identity in the Age of Advanced Artificial Intelligence-12"
  },
  {
    id: "match-2",
    prefix: "[03.20]",
    text: "AI's \"frustration\" or \"excitement\" is a pantomime—a series of probabilistic decisions optimized for engagement, not a reflection of inner states. This pantomime risks manipulation, as users conflate algorithmic empathy with genuine care, particularly in vulnerable contexts like mental health support.",
    source: "1_Ghosh and Ghosh - Who am AI Deconstructing Identity in the Age of Advanced Artificial Intelligence-12"
  },
  {
    id: "match-3",
    prefix: "[05.3]",
    text: "... the AI's ability to \"know\" its user belies a fundamental asymmetry: the user cannot reciprocally know the AI.",
    source: "1_Ghosh and Ghosh - Who am AI Deconstructing Identity in the Age of Advanced Artificial Intelligence-12"
  }
];

const normalizeMatchText = (value: string) =>
  value
    .normalize("NFKC")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();

const HEX_COLOR_RE = /^#([0-9a-f]{3}){1,2}$/i;

const resolveColorHex = (value: string) => {
  const trimmed = value.trim();
  if (HEX_COLOR_RE.test(trimmed)) {
    return trimmed;
  }
  return mapColorToHex(trimmed);
};
// Paleta de colores para el highlight
export const ColorPickerPalette = React.forwardRef<
  HTMLDivElement,
  {
    documentColors: string[];
    systemColors: string[];
    selectedHex?: string;
    onSelectHex: (hex: string) => void;
    onSelectColorName?: (colorName: string, hex: string) => void;
    onClose: () => void;
  }
>(({ documentColors, systemColors, selectedHex, onSelectHex, onSelectColorName, onClose }, ref) => {
  const palette = documentColors.length > 0 ? documentColors : systemColors;
  const selectedColorName = useMemo(() => {
    if (!selectedHex) return "";
    const normalizedSelected = selectedHex.trim().toLowerCase();
    const match = palette.find((color) => resolveColorHex(color).toLowerCase() === normalizedSelected);
    return match || "";
  }, [palette, selectedHex]);
  return (
    <div
      ref={ref}
      className="absolute top-full left-0 mt-2 flex items-center gap-3 rounded-xl border border-neutral-200 bg-white px-3 py-2 shadow-[0_10px_30px_rgba(0,0,0,0.12)] z-[99999] overflow-visible"
    >
      <DocumentColorsFilter
        colors={palette}
        selectedColor={selectedColorName}
        showAllColors={false}
        disableHover
        onSelectColor={(colorName) => {
          const hex = resolveColorHex(colorName);
          onSelectHex(hex);
          onSelectColorName?.(colorName, hex);
          onClose();
        }}
      />
    </div>
  );
});

ColorPickerPalette.displayName = "ColorPickerPalette";

const LoadingDots: React.FC = () => (
  <span className="loading-dots ml-1 inline-flex gap-0.5" aria-hidden="true">
    <span>.</span>
    <span>.</span>
    <span>.</span>
  </span>
);

const buildHighlightStyle = (color: string): React.CSSProperties => ({
  backgroundImage: `linear-gradient(${color}, ${color})`,
  backgroundRepeat: "no-repeat",
  backgroundSize: "100% calc(1em + 4px)",
  backgroundPosition: "0 calc(50% + 0.2em - 2px)",
  boxDecorationBreak: "clone",
  WebkitBoxDecorationBreak: "clone"
});
// Función para dividir texto con highlights múltiples
const splitHighlight = (
  excerpt: string,
  highlightText?: string,
  highlightRange?: [number, number]
): [string, string, string] => {
  if (!highlightText && !highlightRange) {
    return [excerpt, "", ""];
  }

  if (highlightRange) {
    const [start, end] = highlightRange;
    return [
      excerpt.slice(0, start),
      excerpt.slice(start, end),
      excerpt.slice(end)
    ];
  }

  if (highlightText) {
    const hasEllipsis = highlightText.includes("[...]");
    
    if (hasEllipsis) {
      const parts = highlightText.split("[...]").map(p => p.trim()).filter(Boolean);
      const segments: Array<{type: 'text' | 'highlight', content: string}> = [];
      let currentPos = 0;
      
      // Normalizar para búsqueda case-insensitive
      const excerptLower = excerpt.toLowerCase();
      
      parts.forEach((part, idx) => {
        const partLower = part.toLowerCase();
        const startIdx = excerptLower.indexOf(partLower, currentPos);
        if (startIdx === -1) return;
        
        if (startIdx > currentPos) {
          segments.push({
            type: 'text',
            content: excerpt.slice(currentPos, startIdx)
          });
        }
        
        segments.push({
          type: 'highlight',
          content: excerpt.slice(startIdx, startIdx + part.length) // Usar texto original, no normalizado
        });
        
        currentPos = startIdx + part.length;
        
        if (idx < parts.length - 1) {
          const nextPart = parts[idx + 1];
          const nextPartLower = nextPart.toLowerCase();
          const nextIdx = excerptLower.indexOf(nextPartLower, currentPos);
          if (nextIdx > currentPos) {
            segments.push({
              type: 'text',
              content: excerpt.slice(currentPos, nextIdx)
            });
            currentPos = nextIdx;
          }
        }
      });
      
      if (currentPos < excerpt.length) {
        segments.push({
          type: 'text',
          content: excerpt.slice(currentPos)
        });
      }
      
      return ["", "", ""]; // Se maneja con segments
    }
    
    // Normalizar ambos textos para comparación (Unicode NFKC)
    const normalizeText = (text: string) => text.normalize('NFKC').toLowerCase().trim();
    const excerptNorm = normalizeText(excerpt);
    const highlightNorm = normalizeText(highlightText);
    
    const idx = excerptNorm.indexOf(highlightNorm);
    
    if (idx !== -1) {
      // Usar el índice encontrado en el texto normalizado para extraer del original
      return [
        excerpt.slice(0, idx),
        excerpt.slice(idx, idx + highlightText.length),
        excerpt.slice(idx + highlightText.length)
      ];
    }
  }
  
  return [excerpt, "", ""];
};
export const HighlightMatchesCard: React.FC<HighlightMatchesCardProps> = ({
  className,
  label = "02.6",
  title = "Who am AI Deconstructing Identity in...",
  excerpt = "... language models (LLMs), arguing that their perceived selfhood emerges from algorithmic mimicry, anthropomorphic projection, and socio-technical co-construction rather than genuine consciousness.",
  highlightText = "algorithmic mimicry",
  highlightRange,
  matches = DEFAULT_MATCHES,
  initialExpanded = false,
  muted = false,
  matchLabel,
  highlightParts,
  highlightColor = "#2ae600",
  onHighlightColorChange,
  onToggle,
  documentColors = [],
  systemColors = [],
  isActive = false,
  isHovered = false,
  onMagicClick,
  isLoading = false,
  isParagraphStart = false,
  onOpenSource,
  onActivate,
  onRegisterRef,
  onRegisterToggle,
  onRegisterCollapse,
  onRegisterMagic
}) => {
  const [isExpanded, setIsExpanded] = useState(initialExpanded);
  const [showColorPicker, setShowColorPicker] = useState(false);
  const [isTitleHovered, setIsTitleHovered] = useState(false);
  const colorPickerRef = useRef<HTMLSpanElement>(null);
  const componentRef = useRef<HTMLElement>(null);
  const isTitleExpanded = isTitleHovered;

  const [before, highlight, after] = useMemo(
    () => splitHighlight(excerpt, highlightText, highlightRange),
    [excerpt, highlightRange, highlightText]
  );

  // Si la card deja de estar activa desde fuera, colapsar el contenido
  useEffect(() => {
    if (!isActive && isExpanded) {
      setIsExpanded(false);
    }
  }, [isActive, isExpanded]);
  // Detectar highlights múltiples
  const multipleHighlights = useMemo(() => {
    const parts =
      (highlightParts && highlightParts.length > 1 && highlightParts) ||
      (highlightText && highlightText.includes("[...]")
        ? highlightText.split("[...]").map((p) => p.trim()).filter(Boolean)
        : null);
    if (!parts || parts.length < 2) return null;

    const segments: Array<{type: 'text' | 'highlight', content: string}> = [];
    let currentPos = 0;
    const lowerExcerpt = excerpt.toLowerCase();
    
    parts.forEach((part, idx) => {
      const searchPart = part.toLowerCase();
      const startIdx = lowerExcerpt.indexOf(searchPart, currentPos);
      if (startIdx === -1) return;
      
      if (startIdx > currentPos) {
        segments.push({
          type: 'text',
          content: excerpt.slice(currentPos, startIdx)
        });
      }
      
      segments.push({
        type: 'highlight',
        content: excerpt.slice(startIdx, startIdx + part.length)
      });
      
      currentPos = startIdx + part.length;
      
      if (idx < parts.length - 1) {
        const nextPart = parts[idx + 1];
        const nextIdx = lowerExcerpt.indexOf(nextPart.toLowerCase(), currentPos);
        if (nextIdx > currentPos) {
          segments.push({
            type: 'text',
            content: excerpt.slice(currentPos, nextIdx)
          });
          currentPos = nextIdx;
        }
      }
    });
    
    if (currentPos < excerpt.length) {
      segments.push({
        type: 'text',
        content: excerpt.slice(currentPos)
      });
    }
    
    return segments;
  }, [excerpt, highlightText]);
  const filteredMatches = useMemo(() => {
    if (!matches.length) return matches;
    const normalizedHighlight = highlightText ? normalizeMatchText(highlightText) : "";
    const normalizedExcerpt = excerpt ? normalizeMatchText(excerpt) : "";
    return matches.filter((match) => {
      const normalizedMatch = normalizeMatchText(match.text);
      if (normalizedHighlight && normalizedMatch === normalizedHighlight) return false;
      if (normalizedExcerpt && normalizedMatch === normalizedExcerpt) return false;
      return true;
    });
  }, [excerpt, highlightText, matches]);
  const matchLabelText = useMemo(() => {
    if (filteredMatches.length === 0) return "";
    if (matchLabel && filteredMatches.length === matches.length) return matchLabel;
    return `${filteredMatches.length} quotes matched`;
  }, [filteredMatches.length, matchLabel, matches.length]);
  const hasMagicResult = matchLabel !== undefined || filteredMatches.length > 0;
  const collapsedStatus = useMemo(() => {
    if (isLoading) {
      return { text: "Grouping quotes", showDots: true, isAction: false };
    }
    if (!hasMagicResult) {
      return { text: "Find related quotes", showDots: false, isAction: Boolean(onMagicClick) };
    }
    if (filteredMatches.length === 0) {
      return {
        text: "No quotes found. Try to upload more sources.",
        showDots: false,
        isAction: false
      };
    }
    return {
      text: matchLabelText,
      showDots: false,
      isAction: false
    };
  }, [filteredMatches.length, hasMagicResult, isLoading, matchLabelText, onMagicClick]);
  const collapsedRowClasses = cn(
    "mt-2 flex h-6 items-center justify-start text-[12px] font-medium leading-[16px] text-black transition-opacity duration-[180ms] ease-out",
    collapsedStatus.isAction ? "cursor-pointer hover:opacity-70" : "cursor-default"
  );
  const toggle = useCallback(() => {
    if (onActivate) onActivate();
    setIsExpanded((prev) => !prev);
    if (onToggle) onToggle();
  }, [onActivate, onToggle]);
  const collapse = useCallback(() => setIsExpanded(false), []);
  const handleToggleClick = useCallback(
    (event: React.MouseEvent<HTMLButtonElement>) => {
      const target = event.target as HTMLElement | null;
      if (onOpenSource && target?.closest?.("[data-open-source='true']")) {
        event.preventDefault();
        onOpenSource();
        return;
      }
      toggle();
    },
    [onOpenSource, toggle]
  );

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (colorPickerRef.current && !colorPickerRef.current.contains(event.target as Node)) {
        setShowColorPicker(false);
      }
    };

    if (showColorPicker) {
      document.addEventListener("mousedown", handleClickOutside);
      return () => document.removeEventListener("mousedown", handleClickOutside);
    }
  }, [showColorPicker]);

  // Registrar callbacks para control externo
  useEffect(() => {
    if (onRegisterToggle) {
      onRegisterToggle(toggle);
    }
    return () => {
      if (onRegisterToggle) onRegisterToggle(null);
    };
  }, [onRegisterToggle, toggle]);

  useEffect(() => {
    if (onRegisterCollapse) {
      onRegisterCollapse(collapse);
    }
    return () => {
      if (onRegisterCollapse) onRegisterCollapse(null);
    };
  }, [onRegisterCollapse, collapse]);

  useEffect(() => {
    if (!onRegisterMagic) return;
    if (!collapsedStatus.isAction || !onMagicClick || isLoading) {
      onRegisterMagic(null);
      return;
    }
    const handler = () => onMagicClick();
    onRegisterMagic(handler);
    return () => {
      onRegisterMagic(null);
    };
  }, [collapsedStatus.isAction, isLoading, onMagicClick, onRegisterMagic]);

  useEffect(() => {
    if (onRegisterRef) {
      onRegisterRef(componentRef.current);
    }
    return () => {
      if (onRegisterRef) onRegisterRef(null);
    };
  }, [onRegisterRef]);

  return (
    <section
      ref={componentRef}
      className={cn(
        "group relative flex w-full max-w-[656px] flex-col gap-0 overflow-visible transition-all duration-200 ease-in-out outline-none focus:outline-none focus-visible:outline-none",
        (isExpanded || isActive) && "opacity-100",
        !isExpanded && !isActive && "opacity-90 group-hover:opacity-100",
        className
      )}
    >
      <div
        className={cn(
          "flex w-full flex-col transition-all duration-200 ease-in-out",
          "border-l-2 border-transparent"
        )}
      >
        <button
          type="button"
          onClick={handleToggleClick}
          aria-expanded={isExpanded}
          className={cn(
            "relative z-10 flex w-full flex-col gap-6 text-left transition-all duration-[180ms] ease-out",
            "focus:outline-none focus-visible:outline-none",
            muted && !isExpanded ? "text-neutral-500" : "text-neutral-900"
          )}
        >
          <div className="flex min-w-0 items-center gap-6 text-[12px] font-medium leading-[16px] text-black">
            <span
              data-open-source={onOpenSource ? "true" : undefined}
              className={cn(
                "relative flex min-w-0 items-center text-[11px] sm:text-[12px]",
                onOpenSource && "cursor-pointer"
              )}
              style={{
                color: "#000",
                fontFamily: "IBM Plex Sans",
                fontSize: "12px",
                fontStyle: "normal",
                fontWeight: 500,
                lineHeight: "16px"
              }}
              onMouseEnter={() => setIsTitleHovered(true)}
              onMouseLeave={() => setIsTitleHovered(false)}
            >
              <span
                className={cn(
                  "block overflow-hidden whitespace-nowrap text-ellipsis transition-[max-width] duration-[180ms] ease-out",
                  isTitleExpanded ? "max-w-[520px]" : "max-w-[217px]"
                )}
              >
                {title}
              </span>
            </span>
            <span className="shrink-0">{label}</span>
          </div>
          <div className="relative">
            <p
              className={cn(
                "relative font-serif font-normal text-[21px] leading-[27px] text-black",
                isParagraphStart && "indent-8"
              )}
            >
              {multipleHighlights ? (
                <>
                  {multipleHighlights.map((segment, idx) => {
                    if (segment.type === "highlight") {
                      return (
                        <span
                          key={`hl-${idx}`}
                          className="relative inline px-0.5 text-black cursor-pointer transition-all duration-200 outline-none focus:outline-none"
                          style={buildHighlightStyle(highlightColor)}
                          onClick={(e) => {
                            e.stopPropagation();
                            if (onHighlightColorChange && idx === 0) {
                              setShowColorPicker(!showColorPicker);
                            }
                          }}
                        >
                          {segment.content}
                          {idx === 0 && showColorPicker && onHighlightColorChange && (
                            <ColorPickerPalette
                              documentColors={documentColors}
                              systemColors={systemColors}
                              selectedHex={highlightColor}
                              onSelectHex={(hex) => {
                                onHighlightColorChange(hex);
                                setShowColorPicker(false);
                              }}
                              onClose={() => {
                                setShowColorPicker(false);
                              }}
                            />
                          )}
                        </span>
                      );
                    }
                    const dimClass = isExpanded || isActive || isHovered ? "opacity-25" : "group-hover:opacity-25";
                    return (
                      <span
                        key={`txt-${idx}`}
                        className={cn("text-[#919191] transition-opacity duration-200 ease-in-out", dimClass)}
                      >
                        {segment.content}
                      </span>
                    );
                  })}
                </>
              ) : (
                <>
                  {before && (
                    <span
                      className={cn(
                        "text-[#919191] transition-opacity duration-200 ease-in-out",
                        isExpanded || isActive || isHovered ? "opacity-25" : "group-hover:opacity-25"
                      )}
                    >
                      {before}
                    </span>
                  )}
                  {highlight && (
                    <span
                      ref={colorPickerRef}
                      className="relative inline px-0.5 text-black cursor-pointer transition-all duration-200 outline-none focus:outline-none"
                      style={buildHighlightStyle(highlightColor)}
                      onClick={(e) => {
                        e.stopPropagation();
                        if (onHighlightColorChange) {
                          setShowColorPicker(!showColorPicker);
                        }
                      }}
                    >
                      {highlight}
                      {showColorPicker && onHighlightColorChange && (
                        <ColorPickerPalette
                          documentColors={documentColors}
                          systemColors={systemColors}
                          selectedHex={highlightColor}
                          onSelectHex={(hex) => {
                            onHighlightColorChange(hex);
                            setShowColorPicker(false);
                          }}
                          onClose={() => {
                            setShowColorPicker(false);
                          }}
                        />
                      )}
                    </span>
                  )}
                  {after && (
                    <span
                      className={cn(
                        "text-[#919191] transition-opacity duration-200 ease-in-out",
                        isExpanded || isActive || isHovered ? "opacity-25" : "group-hover:opacity-25"
                      )}
                    >
                      {after}
                    </span>
                  )}
                </>
              )}
            </p>
          </div>
        </button>
        <>
          {collapsedStatus.isAction ? (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onMagicClick?.();
              }}
              disabled={!onMagicClick || isLoading}
              className={collapsedRowClasses}
            >
              <span>
                {collapsedStatus.text}
                {collapsedStatus.showDots && <LoadingDots />}
              </span>
            </button>
          ) : (
            <div className={collapsedRowClasses}>
              <span>
                {collapsedStatus.text}
                {collapsedStatus.showDots && <LoadingDots />}
              </span>
            </div>
          )}
        </>
      </div>
    </section>
  );
};
