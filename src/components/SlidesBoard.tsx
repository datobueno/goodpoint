import React, { useEffect, useMemo, useState } from "react";
import { AlertCircle, FileSpreadsheet } from "lucide-react";
import { Slide } from "../types";
import { cn } from "../lib/utils";
import { HighlightMatchesCard } from "./HighlightMatchesCard";
import { mapColorToHex } from "../lib/colorMap";
import { ColorPickerFilter } from "./ColorPickerFilter";
import { HighlightsSearchPanel } from "./HighlightsSearchPanel";
import { PdfSelectionStrip } from "./PdfSelectionStrip";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Skeleton } from "./ui/skeleton";
import { SpacesBoard } from "./SpacesBoard";

const normalizeMatchText = (value: string) =>
  value
    .normalize("NFKC")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();

const stripScoreSuffix = (value: string) => value.replace(/\s*\(\d{1,3}%\)\s*$/, "");

type SlidesBoardProps = {
  slides: Slide[];
  apiBase: string;
  pdfFiles: File[];
  pdfError: string | null;
  onDelete: (id: string) => void;
  onUpdateTitle: (id: string, title: string) => void;
  onUpdateColor: (id: string, color: string) => void;
  onUpdateColorHex?: (id: string, colorHex: string) => void;
  onReorder: (activeId: string, overId: string) => void;
  onMagicClick?: (slide: Slide) => void;
  onDownloadExcel?: () => void;
  canDownloadExcel?: boolean;
  isExcelDownloading?: boolean;
  excelError?: string | null;
  magicStatuses?: Record<
    string,
    {
      state: "idle" | "loading" | "success" | "error" | "abort";
      message?: string;
      description?: string;
      highlights?: { id: string; text: string; color: string; score?: number }[];
      definitions?: { id: string; text: string; score?: number }[];
      examples?: { id: string; text: string; score?: number }[];
    }
  >;
  onPdfFilesSelected: (files: File[]) => void;
  onPdfError: (message: string | null) => void;
  onProcessPdfs: () => void;
  onRetryPdfs?: () => void;
  importError?: string | null;
  isImporting: boolean;
  availableColors: string[];
  documentColors?: string[];
  systemColors?: string[];
  isLoading?: boolean;
  selectedFilter?: string;
  onSelectedFilterChange?: (value: string) => void;
  onOpenSourceView?: (slide: Slide) => void;
  spaces?: Array<{ id: string; name: string; count?: number }>;
  onSelectSpace?: (spaceId: string) => void;
  onCreateSpace?: (name?: string) => void;
};

export const SlidesBoard: React.FC<SlidesBoardProps> = ({
  slides,
  apiBase,
  pdfFiles,
  pdfError,
  onDelete: _onDelete,
  onUpdateTitle: _onUpdateTitle,
  onUpdateColor: _onUpdateColor,
  onUpdateColorHex,
  onReorder: _onReorder,
  onMagicClick,
  onDownloadExcel,
  canDownloadExcel,
  isExcelDownloading,
  excelError,
  magicStatuses,
  onPdfFilesSelected,
  onPdfError,
  onProcessPdfs,
  onRetryPdfs,
  importError,
  isImporting,
  availableColors,
  documentColors = [],
  systemColors = [],
  isLoading = false,
  selectedFilter: selectedFilterProp,
  onSelectedFilterChange,
  onOpenSourceView,
  spaces = [],
  onSelectSpace,
  onCreateSpace
}) => {
  const [localSelectedFilter, setLocalSelectedFilter] = useState("all");
  const selectedFilter = selectedFilterProp ?? localSelectedFilter;
  const setSelectedFilter = React.useCallback(
    (value: string) => {
      if (onSelectedFilterChange) {
        onSelectedFilterChange(value);
      } else {
        setLocalSelectedFilter(value);
      }
    },
    [onSelectedFilterChange]
  );
  const [activeCardIndex, setActiveCardIndex] = useState(-1);
  const [hoveredCardIndex, setHoveredCardIndex] = useState<number | null>(null);
  const [isSearchVisible, setIsSearchVisible] = useState(false);
  const [isSearchClosing, setIsSearchClosing] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchSources, setSearchSources] = useState<string[]>([]);
  const [searchColors, setSearchColors] = useState<string[]>([]);
  const [searchMode, setSearchMode] = useState<'highlights' | 'all'>('highlights');
  const [pendingHighlightId, setPendingHighlightId] = useState<string | null>(null);
  const searchCloseTimeoutRef = React.useRef<number | null>(null);
  const [groupedOffset, setGroupedOffset] = useState(0);
  const handlePdfSelect = React.useCallback(
    (files: File[]) => {
      onPdfError(null);
      onPdfFilesSelected(files);
    },
    [onPdfError, onPdfFilesSelected]
  );
  const handlePdfUpload = React.useCallback(() => {
    if (onRetryPdfs) {
      onRetryPdfs();
      return;
    }
    onProcessPdfs();
  }, [onRetryPdfs, onProcessPdfs]);
  const handleRemovePdf = React.useCallback(
    (index: number) => {
      const nextFiles = pdfFiles.filter((_, idx) => idx !== index);
      onPdfFilesSelected(nextFiles);
      if (!nextFiles.length) {
        onPdfError(null);
      }
    },
    [pdfFiles, onPdfFilesSelected, onPdfError]
  );
  const [groupedMaxHeight, setGroupedMaxHeight] = useState<number | null>(null);
  const [groupedPaddingBottom, setGroupedPaddingBottom] = useState<number>(0);
  const [isAnimating, setIsAnimating] = useState(false);
  const cardRefs = React.useRef<Map<number, HTMLDivElement>>(new Map());
  const cardToggleCallbacks = React.useRef<Map<number, () => void>>(new Map());
  const cardCollapseCallbacks = React.useRef<Map<number, () => void>>(new Map());
  const cardMagicCallbacks = React.useRef<Map<number, () => void>>(new Map());

  const recentSpaces = useMemo(() => {
    if (!spaces.length) return [];
    // Show all spaces (not just those with highlights)
    return spaces.slice(0, 6);
  }, [spaces]);
  const spacesRowVariant = recentSpaces.length > 3 ? "full" : "filled";
  const spacesRow = spacesRowVariant === "full" ? recentSpaces : recentSpaces.slice(0, 3);
  const columnsRef = React.useRef<HTMLDivElement>(null);
  const matchesColumnRef = React.useRef<HTMLDivElement>(null);
  const rafRef = React.useRef<number | null>(null);

  const filterOptions = useMemo(() => {
    if (!slides.length || !availableColors.length) return [];
    return [
      { id: "all", label: "Todos", colors: availableColors, isAll: true },
      ...availableColors.map((color) => ({ id: color, label: color, colors: [color] }))
    ];
  }, [availableColors, slides.length]);

  const sourceOptions = useMemo(() => {
    const seen = new Set<string>();
    const list: string[] = [];
    slides.forEach((slide) => {
      const source = (slide.article || "").trim();
      if (!source) return;
      const key = source.toLowerCase();
      if (seen.has(key)) return;
      seen.add(key);
      list.push(source);
    });
    return list;
  }, [slides]);

  useEffect(() => {
    if (!filterOptions.length) {
      if (selectedFilter !== "all") {
        setSelectedFilter("all");
      }
      return;
    }
    if (selectedFilter === "all") return;
    const normalizedSelected = selectedFilter.trim().toLowerCase();
    const exists = filterOptions.some((option) => option.id.trim().toLowerCase() === normalizedSelected);
    if (!exists) {
      setSelectedFilter("all");
    }
  }, [filterOptions, selectedFilter]);

  const filteredSlides = useMemo(() => {
    if (selectedFilter === "all") return slides;
    const normalizedSelected = selectedFilter.trim().toLowerCase();
    return slides.filter((slide) => {
      const color = (slide.sourceTerm || "Sin color").trim().toLowerCase();
      return color === normalizedSelected;
    });
  }, [slides, selectedFilter]);

  const buildMatches = React.useCallback(
    (slide: Slide) => {
      const result: Array<{ id: string; prefix: string; text: string; source: string }> = [];
      const magic = magicStatuses?.[slide.id];
      if (magic?.definitions) {
        magic.definitions.forEach((def) => {
          result.push({
            id: def.id,
            prefix: "[DEF]",
            text: `${def.text} ${def.score !== undefined ? `(${(def.score * 100).toFixed(0)}%)` : ""}`,
            source: slide.article || "Sin fuente"
          });
        });
      }
      if (magic?.examples) {
        magic.examples.forEach((ex) => {
          result.push({
            id: ex.id,
            prefix: "[EJ]",
            text: `${ex.text} ${ex.score !== undefined ? `(${(ex.score * 100).toFixed(0)}%)` : ""}`,
            source: slide.article || "Sin fuente"
          });
        });
      }
      return result;
    },
    [magicStatuses]
  );

  const filterMatches = React.useCallback((slide: Slide, matches: Array<{ id: string; prefix: string; text: string; source: string }>) => {
    const normalizedHighlight = slide.title ? normalizeMatchText(slide.title) : "";
    const normalizedExcerpt = slide.embedding_text ? normalizeMatchText(slide.embedding_text) : "";
    return matches.filter((match) => {
      const normalizedMatch = normalizeMatchText(stripScoreSuffix(match.text));
      if (normalizedHighlight && normalizedMatch === normalizedHighlight) return false;
      if (normalizedExcerpt && normalizedMatch === normalizedExcerpt) return false;
      return true;
    });
  }, []);

  const getMatchLabel = React.useCallback((slide: Slide) => {
    const magic = magicStatuses?.[slide.id];
    if (!magic) return undefined;
    const count = (magic.definitions?.length || 0) + (magic.examples?.length || 0);
    return `${count} quotes matched`;
  }, [magicStatuses]);

  const displayIndex =
    hoveredCardIndex !== null ? hoveredCardIndex : activeCardIndex >= 0 ? activeCardIndex : null;
  const displaySlide = displayIndex !== null ? filteredSlides[displayIndex] : null;
  const displayMatches = useMemo(() => {
    if (!displaySlide) return [];
    return filterMatches(displaySlide, buildMatches(displaySlide));
  }, [buildMatches, displaySlide, filterMatches]);
  const groupedMatches = useMemo(() => {
    if (!displaySlide || displayMatches.length === 0) return [];
    const groups = new Map<string, Array<{ id: string; prefix: string; text: string; source: string }>>();
    displayMatches.forEach((match) => {
      const key = match.source || "Sin fuente";
      const bucket = groups.get(key);
      if (bucket) {
        bucket.push(match);
      } else {
        groups.set(key, [match]);
      }
    });
    return Array.from(groups.entries()).map(([source, items]) => ({ source, items }));
  }, [displayMatches, displaySlide]);

  const updateGroupedOffset = React.useCallback(() => {
    if (!displaySlide || groupedMatches.length === 0) {
      setGroupedOffset(0);
      setGroupedMaxHeight(null);
      setGroupedPaddingBottom(0);
      return;
    }
    if (typeof window !== "undefined" && window.innerWidth < 1024) {
      setGroupedOffset(0);
      setGroupedMaxHeight(null);
      setGroupedPaddingBottom(0);
      return;
    }
    const container = columnsRef.current;
    const matchesColumn = matchesColumnRef.current;
    const cardElement = displayIndex !== null ? cardRefs.current.get(displayIndex) : null;
    if (!container || !cardElement) {
      setGroupedOffset(0);
      setGroupedMaxHeight(null);
      setGroupedPaddingBottom(0);
      return;
    }
    const containerRect = container.getBoundingClientRect();
    const matchesRect = matchesColumn?.getBoundingClientRect();
    const cardRect = cardElement.getBoundingClientRect();
    const baseTop = matchesRect ? matchesRect.top : containerRect.top;
    const offset = cardRect.top - baseTop;
    setGroupedOffset(offset > 0 ? offset : 0);
    const columnHeight = matchesRect?.height ?? window.innerHeight ?? 0;
    setGroupedMaxHeight(columnHeight || null);
    const cardBottomOffset = cardRect.bottom - baseTop;
    const bottomGap = columnHeight - cardBottomOffset;
    setGroupedPaddingBottom(bottomGap > 0 ? bottomGap : 0);
  }, [displayIndex, displaySlide, groupedMatches.length]);

  const scheduleGroupedOffset = React.useCallback(() => {
    if (typeof window === "undefined") return;
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
    }
    rafRef.current = window.requestAnimationFrame(() => {
      updateGroupedOffset();
      rafRef.current = null;
    });
  }, [updateGroupedOffset]);

  useEffect(() => {
    scheduleGroupedOffset();
  }, [scheduleGroupedOffset, displayIndex, filteredSlides.length, groupedMatches.length]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const handleScroll = () => scheduleGroupedOffset();
    window.addEventListener("scroll", handleScroll, { passive: true });
    window.addEventListener("resize", handleScroll);
    return () => {
      window.removeEventListener("scroll", handleScroll);
      window.removeEventListener("resize", handleScroll);
    };
  }, [scheduleGroupedOffset]);

  const openSearchPanel = React.useCallback(() => {
    if (searchCloseTimeoutRef.current !== null) {
      window.clearTimeout(searchCloseTimeoutRef.current);
      searchCloseTimeoutRef.current = null;
    }
    setIsSearchClosing(false);
    setIsSearchVisible(true);
  }, []);

  const closeSearchPanel = React.useCallback(() => {
    if (!isSearchVisible) return;
    if (searchCloseTimeoutRef.current !== null) {
      window.clearTimeout(searchCloseTimeoutRef.current);
    }
    setIsSearchClosing(true);
    searchCloseTimeoutRef.current = window.setTimeout(() => {
      setIsSearchClosing(false);
      setIsSearchVisible(false);
      searchCloseTimeoutRef.current = null;
    }, 180);
  }, [isSearchVisible]);

  const toggleSearchPanel = React.useCallback(() => {
    if (isSearchVisible && !isSearchClosing) {
      closeSearchPanel();
    } else {
      openSearchPanel();
    }
  }, [closeSearchPanel, isSearchClosing, isSearchVisible, openSearchPanel]);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const isEditable =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable);

      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        if (!isEditable) {
          event.preventDefault();
        }
        toggleSearchPanel();
      }

      if (event.key === "Escape") {
        closeSearchPanel();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [closeSearchPanel, toggleSearchPanel]);

  useEffect(() => {
    if (!isSearchVisible) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [isSearchVisible]);

  useEffect(() => {
    return () => {
      if (searchCloseTimeoutRef.current !== null) {
        window.clearTimeout(searchCloseTimeoutRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (activeCardIndex >= filteredSlides.length) {
      setActiveCardIndex(-1);
    }
    if (hoveredCardIndex !== null && hoveredCardIndex >= filteredSlides.length) {
      setHoveredCardIndex(null);
    }
  }, [activeCardIndex, filteredSlides.length, hoveredCardIndex]);

  // Navegación por teclado simplificada - MOVIDO AQUÍ ANTES DE usarse
  const navigateToIndex = React.useCallback((newIndex: number) => {
    if (isAnimating || newIndex === activeCardIndex) return;
    if (newIndex < 0 || newIndex >= filteredSlides.length) return;

    setIsAnimating(true);
    
    // Cambiar activeIndex directamente
    setHoveredCardIndex(null);
    setActiveCardIndex(newIndex);
    
    // Scroll al nuevo highlight posicionándolo a 128px del top
    const cardElement = cardRefs.current.get(newIndex);
    if (cardElement) {
      const elementTop = cardElement.getBoundingClientRect().top;
      const offsetPosition = window.pageYOffset + elementTop - 128;
      
      window.scrollTo({
        top: offsetPosition,
        behavior: 'smooth'
      });
    }

    // Breve delay para permitir el scroll
    setTimeout(() => {
      setIsAnimating(false);
    }, 100);
  }, [isAnimating, activeCardIndex, filteredSlides.length]);

  useEffect(() => {
    if (!pendingHighlightId) return;
    const slide = slides.find((item) => item.id === pendingHighlightId);
    if (!slide) {
      setPendingHighlightId(null);
      return;
    }
    const desiredColor = (slide.sourceTerm || "Sin color").trim();
    const normalizedDesired = desiredColor.toLowerCase();
    const normalizedFilter = selectedFilter.trim().toLowerCase();

    if (selectedFilter !== "all" && normalizedFilter !== normalizedDesired) {
      setSelectedFilter(desiredColor || "Sin color");
      return;
    }

    const targetIndex = filteredSlides.findIndex((item) => item.id === pendingHighlightId);
    if (targetIndex === -1) {
      if (selectedFilter !== "all") {
        setSelectedFilter("all");
        return;
      }
      setPendingHighlightId(null);
      return;
    }

    navigateToIndex(targetIndex);
    setPendingHighlightId(null);
  }, [filteredSlides, navigateToIndex, pendingHighlightId, selectedFilter, slides]);

  // Cerrar cards al hacer click fuera
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      const target = event.target as Node;
      let inside = false;
      cardRefs.current.forEach((el) => {
        if (el && el.contains(target)) inside = true;
      });
      if (!inside) {
        // Colapsar todas y resetear índice activo
        cardCollapseCallbacks.current.forEach((cb) => cb && cb());
        setActiveCardIndex(-1);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  // Cerrar cards con ESC
  useEffect(() => {
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        // Colapsar todas y resetear índice activo
        cardCollapseCallbacks.current.forEach((cb) => cb && cb());
        setActiveCardIndex(-1);
      }
    };
    document.addEventListener("keydown", handleEscape);
    return () => document.removeEventListener("keydown", handleEscape);
  }, []);

  // Manejar click en card
  const handleCardActivate = React.useCallback((index: number) => {
    if (isAnimating) return;
    // Colapsar cualquier otra card activa para garantizar una sola activa
    cardCollapseCallbacks.current.forEach((cb, idx) => {
      if (idx !== index && cb) cb();
    });
    setActiveCardIndex(index);
  }, [isAnimating]);

  const handleSearchResultSelect = React.useCallback((highlightId: string) => {
    setPendingHighlightId(highlightId);
    closeSearchPanel();
  }, [closeSearchPanel]);

  // Registrar ref de card
  const registerCardRef = React.useCallback((index: number, element: HTMLDivElement | null) => {
    if (element) {
      cardRefs.current.set(index, element);
    } else {
      cardRefs.current.delete(index);
    }
  }, []);

  // Registrar callback de toggle para cada card
  const registerToggleCallback = React.useCallback((index: number, callback: (() => void) | null) => {
    if (callback) {
      cardToggleCallbacks.current.set(index, callback);
    } else {
      cardToggleCallbacks.current.delete(index);
    }
  }, []);

  // Registrar callback de collapse para cada card
  const registerCollapseCallback = React.useCallback((index: number, callback: (() => void) | null) => {
    if (callback) {
      cardCollapseCallbacks.current.set(index, callback);
    } else {
      cardCollapseCallbacks.current.delete(index);
    }
  }, []);

  const registerMagicCallback = React.useCallback((index: number, callback: (() => void) | null) => {
    if (callback) {
      cardMagicCallbacks.current.set(index, callback);
    } else {
      cardMagicCallbacks.current.delete(index);
    }
  }, []);

  // Escuchar eventos de teclado
  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (isSearchVisible) return;
      // Ignorar si el foco está en input, textarea o contenteditable
      const target = event.target as HTMLElement | null;
      const isInteractive = !!target?.closest?.(
        "input, textarea, button, select, a, [role='button'], [role='link']"
      );
      if (isInteractive || target?.isContentEditable) {
        return;
      }

      // Manejar Enter para expandir/colapsar card activa
      if (event.key === 'Enter') {
        event.preventDefault();
        // Si ya hay una card activa, togglearla
        if (activeCardIndex >= 0) {
          const magicCallback = cardMagicCallbacks.current.get(activeCardIndex);
          if (magicCallback) {
            magicCallback();
            return;
          }
          const toggleCallback = cardToggleCallbacks.current.get(activeCardIndex);
          if (toggleCallback) {
            toggleCallback();
          }
          return;
        }
        // Si no hay activa, activar y expandir la primera (si existe)
        if (filteredSlides.length > 0) {
          setActiveCardIndex(0);
          const firstToggle = cardToggleCallbacks.current.get(0);
          if (firstToggle) {
            firstToggle();
          }
        }
        return;
      }

      // Manejar Escape para colapsar card activa (solo colapsar, no toggle)
      if (event.key === 'Escape') {
        if (activeCardIndex >= 0) {
          event.preventDefault();
          const collapseCallback = cardCollapseCallbacks.current.get(activeCardIndex);
          if (collapseCallback) {
            collapseCallback();
          }
          setActiveCardIndex(-1);
        }
        return;
      }

      // Solo procesar ArrowUp y ArrowDown
      if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;

      // Prevenir scroll del navegador
      event.preventDefault();

      // Bloquear input mientras está animando
      if (isAnimating) return;

      // Calcular nuevo índice
      let newIndex = activeCardIndex;
      if (event.key === 'ArrowDown') {
        newIndex = activeCardIndex + 1;
      } else if (event.key === 'ArrowUp') {
        newIndex = activeCardIndex - 1;
      }

      // Navegar al nuevo índice
      navigateToIndex(newIndex);
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [activeCardIndex, isAnimating, isSearchVisible, navigateToIndex, filteredSlides.length]);

  const renderSkeletons = () => (
    <div className="grid gap-12">
      {[1, 2, 3].map((idx) => (
        <div key={`skeleton-${idx}`} className="flex items-start gap-3 rounded-xl border border-border/60 bg-card/50 p-4 shadow-sm">
          <Skeleton className="mt-2 h-8 w-8 rounded-lg" />
          <div className="flex-1 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Skeleton className="h-5 w-12 rounded-md" />
                <Skeleton className="h-8 w-28 rounded-md" />
              </div>
              <div className="flex items-center gap-2">
                <Skeleton className="h-8 w-8 rounded-md" />
                <Skeleton className="h-8 w-8 rounded-md" />
              </div>
            </div>
            <Skeleton className="h-5 w-3/4 rounded-md" />
            <Skeleton className="h-16 w-full rounded-md" />
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <Skeleton className="h-4 w-32 rounded-md" />
              <Skeleton className="h-4 w-10 rounded-md" />
            </div>
          </div>
        </div>
      ))}
    </div>
  );

  return (
    <div>
      <div
        className="grid gap-6 lg:grid-cols-12 lg:items-start"
        onMouseLeave={() => setHoveredCardIndex(null)}
      >
        <div ref={columnsRef} className="flex flex-col gap-6 lg:col-span-7">
          <div className="space-y-3">
            <PdfSelectionStrip
              files={pdfFiles}
              onSelectFiles={handlePdfSelect}
              onUpload={handlePdfUpload}
              isUploading={isImporting}
              onRemoveFile={handleRemovePdf}
            />
            {(pdfError || importError) && (
              <div className="flex items-start gap-3 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
                <AlertCircle className="mt-0.5 h-4 w-4" />
                <div>
                  <p className="font-semibold">No se pudo importar.</p>
                  <p>{importError || pdfError}</p>
                </div>
              </div>
            )}
          </div>
          <div className="flex flex-col gap-2">
            <p
              className="w-[240px] text-[12px] font-medium leading-[16px] text-black"
              style={{ fontFamily: "IBM Plex Sans" }}
            >
              Recent used
            </p>
            <SpacesBoard
              rows={[{ id: "recent", spaces: spacesRow, variant: spacesRowVariant }]}
              onSelectSpace={onSelectSpace}
              onCreateSpace={onCreateSpace}
              className="w-full gap-0 p-0"
              rowClassName="w-full"
            />
          </div>
          <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
            <div>
              <h2 className="text-xl font-semibold">Highlights detectados</h2>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant="secondary" className="rounded-full px-3 py-1 text-xs font-semibold">
                {filteredSlides.length} {filteredSlides.length === 1 ? "slide" : "slides"}
              </Badge>
              {onDownloadExcel && (
                <Button
                  variant="outline"
                  size="icon"
                  className="h-9 w-9"
                  onClick={onDownloadExcel}
                  disabled={!canDownloadExcel || isExcelDownloading}
                  title={excelError || "Descargar resumen_highlights.xlsx"}
                  aria-label="Descargar Excel de highlights"
                >
                  {isExcelDownloading ? (
                    <span className="text-[10px] font-semibold">...</span>
                  ) : (
                    <FileSpreadsheet className="h-4 w-4" />
                  )}
                </Button>
              )}
            </div>
          </div>
          <div className="flex flex-col gap-6 lg:flex-row lg:items-start lg:gap-6">
            <div className="relative z-10 flex justify-center shrink-0 lg:w-[80px] lg:overflow-visible lg:self-start lg:sticky lg:top-6">
              <ColorPickerFilter
                documentColors={documentColors}
                systemColors={systemColors}
                selectedColor={selectedFilter}
                onSelectColor={setSelectedFilter}
              />
            </div>
            <div className="flex-1">
              {isLoading ? (
                renderSkeletons()
              ) : filteredSlides.length === 0 ? (
                <div className="rounded-xl border border-dashed border-muted bg-muted/50 px-4 py-8 text-center text-sm text-muted-foreground">
                  <p className="font-semibold text-foreground">No hay slides.</p>
                  <p className="mt-1">Importa un archivo con las columnas "Color" y "Texto".</p>
                  {isImporting && <p className="mt-2 text-primary">Importando…</p>}
                </div>
              ) : (
                <div className="flex w-full flex-col gap-12">
                  {filteredSlides.map((slide, index) => {
                    const page = typeof slide.page === "number" ? String(slide.page).padStart(2, "0") : "??";
                    const line = typeof slide.lineStart === "number" ? slide.lineStart : "?";
                    const label = `${page}.${line}`;
                    const title = slide.article || "Sin artículo";
                    const excerpt = slide.embedding_text || slide.title;
                    const highlightText = slide.title;
                    const highlightParts = slide.highlight_parts;
                    const colorHex = slide.color_hex || mapColorToHex(slide.sourceTerm || "");
                    const matches = buildMatches(slide);
                    const matchLabel = getMatchLabel(slide);

                    return (
                      <div
                        key={slide.id}
                        onMouseEnter={() => setHoveredCardIndex(index)}
                      >
                        <HighlightMatchesCard
                          label={label}
                          title={title}
                          excerpt={excerpt}
                          highlightText={highlightText}
                          highlightParts={highlightParts}
                          matches={matches}
                          matchLabel={matchLabel}
                          onMagicClick={onMagicClick ? () => onMagicClick(slide) : undefined}
                          onOpenSource={onOpenSourceView ? () => onOpenSourceView(slide) : undefined}
                          isLoading={magicStatuses?.[slide.id]?.state === "loading"}
                          initialExpanded={false}
                          highlightColor={colorHex}
                          onHighlightColorChange={onUpdateColorHex ? (hex) => onUpdateColorHex(slide.id, hex) : undefined}
                          documentColors={documentColors}
                          systemColors={systemColors}
                          isActive={activeCardIndex === index}
                          isHovered={hoveredCardIndex === index}
                          isParagraphStart={slide.isParagraphStart}
                          onActivate={() => handleCardActivate(index)}
                          onRegisterRef={(el) => registerCardRef(index, el as HTMLDivElement | null)}
                          onRegisterToggle={(cb) => registerToggleCallback(index, cb)}
                          onRegisterCollapse={(cb) => registerCollapseCallback(index, cb)}
                          onRegisterMagic={(cb) => registerMagicCallback(index, cb)}
                        />
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
        <div ref={matchesColumnRef} className="lg:col-span-5 lg:self-start lg:sticky lg:top-0 lg:h-screen">
          {groupedMatches.length > 0 && (
            <div
              key={displaySlide?.id || "grouped"}
              className="fade-in w-full"
            >
              <div
                className="scrollbar-hidden flex w-full flex-col gap-8 lg:h-full lg:overflow-y-auto lg:overscroll-contain"
                style={{
                  maxHeight: groupedMaxHeight ? `${groupedMaxHeight}px` : undefined,
                  paddingTop: groupedOffset ? `${groupedOffset}px` : undefined,
                  paddingBottom: groupedPaddingBottom ? `${groupedPaddingBottom}px` : "0px"
                }}
                >
                {groupedMatches.map((group, idx) => (
                  <div key={`${group.source}-${idx}`} className="flex flex-col gap-4 text-black">
                    <div className="flex flex-col gap-4 whitespace-pre-wrap break-words">
                      {group.items.map((match) => (
                        <p key={match.id}>
                          <span
                            className="text-[16px] font-medium italic leading-[27px]"
                            style={{ fontFamily: "IBM Plex Sans" }}
                          >
                            {match.prefix}{" "}
                          </span>
                          <span
                            className="text-[18px] font-medium leading-[26px]"
                            style={{ fontFamily: "IBM Plex Sans" }}
                          >
                            {match.text}
                          </span>
                        </p>
                      ))}
                    </div>
                    <p
                      className="text-[12px] font-medium leading-[20px] text-black"
                      style={{ fontFamily: "IBM Plex Sans" }}
                    >
                      {group.source}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
      {isSearchVisible && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 py-6"
          role="dialog"
          aria-modal="true"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) {
              closeSearchPanel();
            }
          }}
        >
          <HighlightsSearchPanel
            apiBase={apiBase}
            sourceOptions={sourceOptions}
            colorOptions={availableColors}
            className={cn(
              "w-full",
              isSearchClosing ? "search-panel-slide-out" : "search-panel-slide-in"
            )}
            autoFocus
            query={searchQuery}
            selectedSources={searchSources}
            selectedColors={searchColors}
            searchMode={searchMode}
            onSearchModeChange={setSearchMode}
            onQueryChange={setSearchQuery}
            onSelectedSourcesChange={setSearchSources}
            onSelectedColorsChange={setSearchColors}
            onSelectResult={handleSearchResultSelect}
          />
        </div>
      )}
    </div>
  );
};
