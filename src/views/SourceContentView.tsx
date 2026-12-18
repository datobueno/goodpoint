import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  closestCenter,
  DndContext,
  DragOverlay,
  PointerSensor,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import { toast } from "sonner";
import {
  PanelRightClose,
  PanelRightOpen,
  Plus,
  SquareSplitHorizontal,
  X,
} from "lucide-react";
import { CreateHighlightPayload, HighlightCluster, Slide, SourceListItem } from "../types";
import { cn } from "../lib/utils";
import {
  buildNormalizedIndexMap,
  findMatchInNormalized,
  normalizeForMatch
} from "../lib/highlightSegments";
import { PdfSelectionStrip } from "../components/PdfSelectionStrip";
import { ContentList } from "../components/ContentList";
import type { MoveToItemData } from "../components/MoveToDropdown";
import { SourceSearch } from "../components/SourceSearch";
import { ActionBar } from "../components/ActionBar";
import { SourceAnnotationsSidebar } from "../components/SourceAnnotationsSidebar";
import { SourceHighlightList } from "../components/SourceHighlightList";
import { SourceTextPanel } from "../components/SourceTextPanel";
import { FindRelatedArticlesButton } from "../components/FindRelatedArticlesButton";
import { ArxivResultsPanel } from "../components/ArxivResultsPanel";
import {
  SplitReaderDragOverlay,
  SplitReaderPane,
  SplitReaderTab,
  useSplitReaderLayout,
} from "../components/reader";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import {
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
} from "../components/ui/resizable";
import { GlobalSearchPanel } from "../components/GlobalSearchPanel";
import {
  type SearchScopeData,
  type SearchScopeOption,
} from "../components/HighlightsSearchPanel";
import {
  ArxivResponse,
  fetchDocumentOutline,
  fetchFolderOutline,
  fetchSourceFullContent,
  getCachedDocumentOutline,
  getCachedFolderOutline,
  type SemanticSearchResult,
} from "../lib/api";
import type { DocumentOutlineResponse } from "../lib/api";

const extractSourceText = (data: any) =>
  data.content?.pages
    ?.map((page: any) => page.blocks?.map((block: any) => block.text).join("\n\n") || "")
    .join("\n\n\n") || "";

const buildSplitSearchMeta = (
  splitPanes: Array<{ id: string }>,
  splitSearchMatchCounts: Record<string, number>,
  selectedSearchPaneId: string | null,
  searchMatchIndex: number
) => {
  const panesInScope =
    selectedSearchPaneId && splitPanes.some((pane) => pane.id === selectedSearchPaneId)
      ? splitPanes.filter((pane) => pane.id === selectedSearchPaneId)
      : splitPanes;
  const perPane = panesInScope.map((pane) => ({
    paneId: pane.id,
    count: splitSearchMatchCounts[pane.id] ?? 0,
  }));
  const maxCount = perPane.reduce((currentMax, pane) => Math.max(currentMax, pane.count), 0);
  const globalOrder: Array<{ paneId: string; localIndex: number }> = [];

  for (let localIndex = 0; localIndex < maxCount; localIndex += 1) {
    perPane.forEach((pane) => {
      if (pane.count <= localIndex) return;
      globalOrder.push({
        paneId: pane.paneId,
        localIndex,
      });
    });
  }

  return {
    total: globalOrder.length,
    perPane,
    globalOrder,
    activeMatch: globalOrder[searchMatchIndex] ?? null,
  };
};

type SourceContentViewProps = {
  apiBase: string;
  highlights: Slide[];
  activeHighlightId?: string | null;
  sourcePdfHash?: string | null;
  uploadedPdfHash?: string | null;
  onClose: () => void;
  onHighlightColorChange?: (highlightId: string, colorHex: string) => void;
  onCreateHighlight?: (payload: CreateHighlightPayload) => Promise<void> | void;
  onRemoveHighlight?: (highlightId: string) => void;
  selectedColor: string;
  onSelectedColorChange: (color: string) => void;
  documentColors: string[];
  systemColors: string[];
  pdfFiles?: File[];
  onSelectFiles?: (files: File[]) => void;
  onProcessPdfs?: () => void;
  isPdfProcessing?: boolean;
  spaces?: Array<{ id: string; name: string; count?: number }>;
  clusters?: HighlightCluster[];
  onMoveToSpace?: (spaceId: string, highlightIds: string[]) => void;
  onCreateSpace?: (name?: string) => void;
  onCreateCluster?: (name?: string) => void;
  onCreateClusterWithHighlights?: (highlightIds: string[], anchorHighlightId?: string) => void;
  onAssignHighlightToCluster?: (clusterId: string, highlightIds: string[]) => void;
  onRemoveHighlightFromCluster?: (clusterId: string, highlightIds: string[]) => void;
  onRefreshClusters?: () => void;
  onRefreshHighlights?: () => void;
  /** Optional label to display in the header (e.g., space name) */
  headerTitle?: string;
  /** When true, hides the source text panel (for space views) */
  hideSourcePanel?: boolean;
  /** Navigate to a space view */
  onNavigateToSpace?: (spaceId: string) => void;
  /** Open a source when clicking a highlight title */
  onOpenHighlightSource?: (highlight: Slide) => void;
  /** Optional folder scopes available for cmd+k overlay */
  searchScopeOptions?: SearchScopeOption[];
  /** Default selected folder scopes when cmd+k opens */
  searchInitialScopeKeys?: string[];
  /** Resolve folder scope data on demand */
  onResolveSearchScope?: (scopeKey: string) => Promise<SearchScopeData>;
  /** Backend outline scope for document/folder mode */
  outlineScope?: { type: "document" | "folder"; key: string };
  /** Open a source by PDF hash */
  onOpenSourceByHash?: (sourceHash: string, outlineAnchorText?: string) => void;
  readerTabs?: SourceListItem[];
  activeReaderHash?: string | null;
  availableSources?: SourceListItem[];
  onActivateReaderTab?: (sourceHash: string) => void;
  onCloseReaderTab?: (sourceHash: string) => void;
  onOpenAdditionalSource?: (sourceHash: string) => void;
  onReorderReaderTabs?: (orderedSourceHashes: string[]) => void;
  outlineAnchorText?: string;
  outlineAnchorToken?: number;
};

export const SourceContentView: React.FC<SourceContentViewProps> = (props) => {
  const {
    apiBase,
    highlights,
    activeHighlightId,
    sourcePdfHash: explicitSourcePdfHash,
    uploadedPdfHash,
    onClose,
    onHighlightColorChange,
    onCreateHighlight,
    onRemoveHighlight,
    selectedColor,
    documentColors,
    systemColors,
    pdfFiles = [],
    onSelectFiles,
    onProcessPdfs,
    isPdfProcessing = false,
    spaces = [],
    clusters = [],
    onMoveToSpace,
    onCreateSpace,
    onCreateClusterWithHighlights,
    onAssignHighlightToCluster,
    onRemoveHighlightFromCluster,
    onRefreshClusters,
    onRefreshHighlights,
    headerTitle,
    hideSourcePanel = false,
    onNavigateToSpace,
  onOpenHighlightSource,
  searchScopeOptions = [],
  searchInitialScopeKeys = [],
    onResolveSearchScope,
    outlineScope,
    onOpenSourceByHash,
    readerTabs = [],
    activeReaderHash = null,
    availableSources = [],
    onActivateReaderTab,
    onCloseReaderTab,
    onOpenAdditionalSource,
    onReorderReaderTabs,
    outlineAnchorText,
    outlineAnchorToken
  } = props;
  const [fullText, setFullText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [prefetchedTexts, setPrefetchedTexts] = useState<Record<string, string>>({});
  const [prefetchedLoading, setPrefetchedLoading] = useState<Record<string, boolean>>({});
  const [prefetchedErrors, setPrefetchedErrors] = useState<Record<string, string | null>>({});
  const [activeId, setActiveId] = useState<string | null>(activeHighlightId ?? null);
  const [selectedHighlightIds, setSelectedHighlightIds] = useState<string[]>([]);
  const [isActionMenuOpen, setIsActionMenuOpen] = useState(false);
  const [isActionMenuActive, setIsActionMenuActive] = useState(false);
  const [actionMenuIndex, setActionMenuIndex] = useState(0);
  const [viewMode] = useState<"clusters" | "highlights">("clusters");
  // arXiv related articles state (PRD-0905)
  const [arxivResults, setArxivResults] = useState<ArxivResponse | null>(null);
  const [arxivLoading, setArxivLoading] = useState(false);
  const [arxivError, setArxivError] = useState<string | null>(null);
  const [showArxivPanel, setShowArxivPanel] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [isSearchActive, setIsSearchActive] = useState(false);
  const [searchMatchCount, setSearchMatchCount] = useState(0);
  const [searchMatchIndex, setSearchMatchIndex] = useState(0);
  const [splitSearchMatchCounts, setSplitSearchMatchCounts] = useState<Record<string, number>>({});
  const [selectedSearchPaneId, setSelectedSearchPaneId] = useState<string | null>(null);
  const [isTextFading, setIsTextFading] = useState(false);
  const [isSearchPanelVisible, setIsSearchPanelVisible] = useState(false);
  const [searchPanelQuery, setSearchPanelQuery] = useState("");
  const [searchPanelSelectedSources, setSearchPanelSelectedSources] = useState<string[]>([]);
  const [searchPanelSelectedColors, setSearchPanelSelectedColors] = useState<string[]>([]);
  const [searchPanelSelectedScopes, setSearchPanelSelectedScopes] = useState<string[]>([]);
  const [searchPanelSearchMode, setSearchPanelSearchMode] = useState<"highlights" | "all">("all");
  const [isSourcePickerOpen, setIsSourcePickerOpen] = useState(false);
  const [sourcePickerQuery, setSourcePickerQuery] = useState("");
  const [readerMode, setReaderMode] = useState<"annotations" | "outline">("annotations");
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [outlineResponse, setOutlineResponse] = useState<DocumentOutlineResponse | null>(null);
  const [outlineLoading, setOutlineLoading] = useState(false);
  const [outlineError, setOutlineError] = useState<string | null>(null);
  const outlineRequestVersionRef = useRef(0);
  const viewRootRef = useRef<HTMLDivElement | null>(null);
  const itemRefs = useRef<Map<string, HTMLDivElement>>(new Map());
  const textScrollRef = useRef<HTMLDivElement | null>(null);
  const pendingScrollTopRef = useRef<number | null>(null);
  const fullTextCacheRef = useRef<Map<string, string>>(new Map());
  const sourcePickerInputRef = useRef<HTMLInputElement | null>(null);

  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: { distance: 6 },
    })
  );

  const normalizedApiBase = useMemo(() => apiBase.replace(/\/$/, ""), [apiBase]);
  const resolvedSourcePdfHash = useMemo(
    () => {
      if (explicitSourcePdfHash) {
        return explicitSourcePdfHash;
      }

      // Priorizar el hash subido manualmente
      if (uploadedPdfHash) {
        return uploadedPdfHash;
      }
      
      // Fallback: buscar en highlights
      return highlights.find((item) => item.pdf_hash)?.pdf_hash;
    },
    [explicitSourcePdfHash, highlights, uploadedPdfHash]
  );
  const sourceLabel = useMemo(() => {
    const source = highlights.find((item) => (item.article || "").trim())?.article || "";
    return source.trim() || resolvedSourcePdfHash || "Sin fuente";
  }, [highlights, resolvedSourcePdfHash]);
  const readerTabHashes = useMemo(
    () => readerTabs.map((tab) => (tab.pdf_hash || "").trim()).filter(Boolean),
    [readerTabs]
  );
  const readerTabsByHash = useMemo(() => new Set(readerTabHashes), [readerTabHashes]);
  const {
    addPane: addSplitPane,
    clearPendingInsert,
    closeTabLocally,
    draggedTabHash,
    focusedPaneId,
    handleDragCancel: handleSplitDragCancel,
    handleDragEnd: finishSplitDrag,
    handleDragOver: handleSplitDragOver,
    handleDragStart: handleSplitDragStart,
    panes: splitPanes,
    queueInsertIntoPane,
    selectTab: selectSplitTab,
    showSplitView: hasSplitLayout,
  } = useSplitReaderLayout({
    externalHashes: readerTabHashes,
    activeHash: activeReaderHash ?? resolvedSourcePdfHash ?? null,
  });
  const filteredSourceOptions = useMemo(() => {
    const normalizedQuery = sourcePickerQuery.trim().toLowerCase();
    return availableSources.filter((source) => {
      const pdfHash = (source.pdf_hash || "").trim();
      if (!pdfHash || readerTabsByHash.has(pdfHash)) return false;
      if (!normalizedQuery) return true;
      const sourceLabel = `${source.title || ""} ${source.source}`.toLowerCase();
      return sourceLabel.includes(normalizedQuery);
    });
  }, [availableSources, readerTabsByHash, sourcePickerQuery]);
  const splitSearchMeta = useMemo(
    () =>
      buildSplitSearchMeta(
        splitPanes,
        splitSearchMatchCounts,
        selectedSearchPaneId,
        searchMatchIndex
      ),
    [searchMatchIndex, selectedSearchPaneId, splitPanes, splitSearchMatchCounts]
  );
  const outlineScopeKey = useMemo(
    () => (outlineScope ? `${outlineScope.type}:${outlineScope.key}` : null),
    [outlineScope]
  );
  const showSplitView = !hideSourcePanel && hasSplitLayout;
  const cachedOutline = useMemo(() => {
    if (!outlineScope) return null;
    return outlineScope.type === "document"
      ? getCachedDocumentOutline(outlineScope.key)
      : getCachedFolderOutline(outlineScope.key);
  }, [outlineScope]);
  const canShowPdfStrip = Boolean(onSelectFiles && onProcessPdfs);
  const handleRemovePdf = useCallback(
    (index: number) => {
      if (!onSelectFiles) return;
      const nextFiles = pdfFiles.filter((_, idx) => idx !== index);
      onSelectFiles(nextFiles);
    },
    [onSelectFiles, pdfFiles]
  );

  useEffect(() => {
    outlineRequestVersionRef.current += 1;
    setReaderMode("annotations");
    setOutlineResponse(cachedOutline ?? null);
    setOutlineError(null);
    setOutlineLoading(false);
  }, [cachedOutline, outlineScopeKey]);

  const loadOutline = useCallback(async () => {
    if (!outlineScope) return;
    const requestVersion = outlineRequestVersionRef.current + 1;
    outlineRequestVersionRef.current = requestVersion;
    setOutlineLoading(true);
    setOutlineError(null);
    try {
      const response =
        outlineScope.type === "document"
          ? await fetchDocumentOutline(outlineScope.key)
          : await fetchFolderOutline(outlineScope.key);
      if (outlineRequestVersionRef.current !== requestVersion) return;
      setOutlineResponse(response);
    } catch (error) {
      if (outlineRequestVersionRef.current !== requestVersion) return;
      const message = error instanceof Error ? error.message : "No se pudo cargar el esquema.";
      setOutlineError(message);
    } finally {
      if (outlineRequestVersionRef.current === requestVersion) {
        setOutlineLoading(false);
      }
    }
  }, [outlineScope]);

  useEffect(() => {
    if (!outlineScope) return;
    if (cachedOutline) {
      return;
    }
    void loadOutline();
  }, [cachedOutline, loadOutline, outlineScope]);

  const filteredHighlights = useMemo(() => {
    if (selectedColor === "all") return highlights;
    const normalized = selectedColor.trim().toLowerCase();
    return highlights.filter((highlight) => {
      const color = (highlight.sourceTerm || "Sin color").trim().toLowerCase();
      return color === normalized;
    });
  }, [highlights, selectedColor]);

  const orderedHighlights = useMemo(() => {
    if (!filteredHighlights.length || !fullText) return filteredHighlights;
    const { normalized, indexMap } = buildNormalizedIndexMap(fullText);
    const resolveParts = (highlight: Slide) => {
      if (highlight.highlight_parts && highlight.highlight_parts.length > 1) {
        return highlight.highlight_parts;
      }
      const text = highlight.title || "";
      if (!text.includes("[...]")) return null;
      const parts = text
        .split("[...]")
        .map((part) => part.trim())
        .filter(Boolean);
      return parts.length > 1 ? parts : null;
    };
    const withPositions = filteredHighlights.map((highlight, index) => {
      const parts = resolveParts(highlight);
      const queryText = parts && parts.length ? parts[0] : highlight.title || "";
      const query = normalizeForMatch(queryText);
      const match = query ? findMatchInNormalized(normalized, indexMap, query, 0) : null;
      return {
        highlight,
        position: match ? match.start : Number.MAX_SAFE_INTEGER,
        order: index
      };
    });
    withPositions.sort((a, b) => {
      if (a.position === b.position) {
        return a.order - b.order;
      }
      return a.position - b.position;
    });
    return withPositions.map((item) => item.highlight);
  }, [filteredHighlights, fullText]);

  const [listHighlights, setListHighlights] = useState<Slide[]>(orderedHighlights);

  useEffect(() => {
    setListHighlights((prev) => {
      // If no previous items or no new items, use the new list directly
      if (!prev.length || !orderedHighlights.length) return orderedHighlights;
      
      // Check if we're switching to a completely different set of highlights
      // (e.g., from PDF view to space view)
      const nextIds = new Set(orderedHighlights.map((item) => item.id));
      const hasOverlap = prev.some((item) => nextIds.has(item.id));
      
      // If no overlap, we're viewing a different source - use new list directly
      if (!hasOverlap) return orderedHighlights;
      
      // Merge logic for when we're updating the same source
      const nextById = new Map(orderedHighlights.map((item) => [item.id, item]));
      const merged: Slide[] = [];
      const seen = new Set<string>();

      prev.forEach((item) => {
        const updated = nextById.get(item.id);
        if (!updated) return;
        merged.push(updated);
        seen.add(item.id);
      });

      orderedHighlights.forEach((item) => {
        if (seen.has(item.id)) return;
        merged.push(item);
      });

      return merged;
    });
  }, [orderedHighlights]);

  const displayHighlights = listHighlights;
  const searchPanelSourceOptions = useMemo(() => {
    const seen = new Set<string>();
    const items: string[] = [];
    displayHighlights.forEach((highlight) => {
      const source = (highlight.article || "").trim();
      if (!source) return;
      const key = source.toLowerCase();
      if (seen.has(key)) return;
      seen.add(key);
      items.push(source);
    });
    return items;
  }, [displayHighlights]);
  const searchPanelColorOptions = useMemo(() => {
    const seen = new Set<string>();
    const items: string[] = [];
    displayHighlights.forEach((highlight) => {
      const color = (highlight.sourceTerm || "").trim();
      if (!color) return;
      const key = color.toLowerCase();
      if (seen.has(key)) return;
      seen.add(key);
      items.push(color);
    });
    return items;
  }, [displayHighlights]);
  const searchPanelHighlights = useMemo(
    () =>
      displayHighlights.map((highlight) => ({
        id: highlight.id,
        highlighted_text: highlight.title || "",
        embedded_text: highlight.embedding_text || highlight.title || "",
        source: highlight.article || sourceLabel,
        pdf_hash: highlight.pdf_hash || undefined,
        color: highlight.sourceTerm || "",
        color_hex: highlight.color_hex,
        page: highlight.page ?? null,
      })),
    [displayHighlights, sourceLabel]
  );
  const searchPanelPdfHashes = useMemo(() => {
    const seen = new Set<string>();
    const hashes: string[] = [];
    displayHighlights.forEach((highlight) => {
      const pdfHash = (highlight.pdf_hash || "").trim();
      if (!pdfHash || seen.has(pdfHash)) return;
      seen.add(pdfHash);
      hashes.push(pdfHash);
    });
    return hashes;
  }, [displayHighlights]);
  const searchPanelScopeDataByKey = useMemo<Record<string, SearchScopeData>>(() => {
    if (!searchInitialScopeKeys.length) return {};

    return Object.fromEntries(
      searchInitialScopeKeys.map((scopeKey) => [
        scopeKey,
        {
          highlights: searchPanelHighlights,
          pdfHashes: searchPanelPdfHashes,
        },
      ])
    );
  }, [searchInitialScopeKeys, searchPanelHighlights, searchPanelPdfHashes]);

  const activeHighlight = useMemo(() => {
    if (!activeId) return null;
    return displayHighlights.find((highlight) => highlight.id === activeId) ?? null;
  }, [activeId, displayHighlights]);

  const headerLabel = useMemo(() => {
    // Use explicit headerTitle if provided (e.g., for space views)
    if (headerTitle) return headerTitle;
    const clusterId = activeHighlight?.clusterId;
    const clusterLabel =
      activeHighlight?.clusterName ||
      (clusterId ? clusters.find((cluster) => cluster.id === clusterId)?.name : null) ||
      clusterId;
    return (clusterLabel || sourceLabel).trim();
  }, [activeHighlight, clusters, headerTitle, sourceLabel]);
  const outlineItems = outlineResponse?.items ?? [];
  const outlineScopeLabel = outlineResponse?.scope_label || headerLabel;
  const outlineSourceDocumentCount =
    outlineResponse?.source_document_count ?? (outlineScope?.type === "document" ? 1 : null);
  const isOutlineMode = readerMode === "outline" && Boolean(outlineScope);
  const showOutlineToggle = Boolean(outlineScope);

  const menuItems = useMemo<MoveToItemData[]>(() => {
    const base: MoveToItemData[] = [
      { id: "__new__", label: "New space", isNew: true }
    ];
    return base.concat(
      spaces.map((space) => ({
        id: space.id,
        label: space.name
      }))
    );
  }, [spaces]);

  const toggleSelectedHighlight = useCallback((highlightId: string) => {
    setSelectedHighlightIds((prev) => {
      if (prev.includes(highlightId)) {
        return prev.filter((id) => id !== highlightId);
      }
      return [...prev, highlightId];
    });
  }, []);

  const toggleSelectAll = useCallback(() => {
    setSelectedHighlightIds((prev) => {
      if (prev.length === displayHighlights.length) {
        return [];
      }
      return displayHighlights.map((h) => h.id);
    });
  }, [displayHighlights]);

  useEffect(() => {
    if (!activeHighlightId) return;
    const exists = displayHighlights.some((highlight) => highlight.id === activeHighlightId);
    if (exists) {
      setActiveId(activeHighlightId);
    }
  }, [activeHighlightId, displayHighlights]);

  useEffect(() => {
    if (!displayHighlights.length) {
      setActiveId(null);
      return;
    }
    const exists = activeId && displayHighlights.some((highlight) => highlight.id === activeId);
    if (!exists) {
      setActiveId(null);
    }
  }, [activeId, displayHighlights]);

  useEffect(() => {
    if (!displayHighlights.length) {
      setSelectedHighlightIds([]);
      return;
    }
    setSelectedHighlightIds((prev) =>
      prev.filter((id) => displayHighlights.some((highlight) => highlight.id === id))
    );
  }, [displayHighlights]);

  useEffect(() => {
    if (selectedHighlightIds.length) return;
    setIsActionMenuOpen(false);
    setIsActionMenuActive(false);
  }, [selectedHighlightIds.length]);

  useEffect(() => {
    if (viewMode !== "clusters") return;
    setSelectedHighlightIds([]);
    setIsActionMenuOpen(false);
    setIsActionMenuActive(false);
  }, [viewMode]);

  useEffect(() => {
    setIsTextFading(false);
    const frame = requestAnimationFrame(() => setIsTextFading(true));
    return () => cancelAnimationFrame(frame);
  }, [activeId]);

  useEffect(() => {
    if (isActionMenuOpen) return;
    setIsActionMenuActive(false);
  }, [isActionMenuOpen]);

  useEffect(() => {
    if (actionMenuIndex < menuItems.length) return;
    setActionMenuIndex(menuItems.length ? menuItems.length - 1 : 0);
  }, [actionMenuIndex, menuItems.length]);

  const handleSearchOpen = useCallback(() => {
    setIsSearchActive(true);
  }, []);

  const handleSearchClose = useCallback(() => {
    setIsSearchActive(false);
    setSearchQuery("");
    setSearchMatchCount(0);
    setSearchMatchIndex(0);
  }, []);

  const handleSearchQueryChange = useCallback((value: string) => {
    setSearchQuery(value);
    setIsSearchActive(true);
    setSearchMatchIndex(0);
  }, []);

  const handleToggleSelectedSearchPane = useCallback(
    (paneId: string) => {
      const currentActiveMatch = splitSearchMeta.activeMatch;
      const nextSelectedPaneId = selectedSearchPaneId === paneId ? null : paneId;
      const nextMeta = buildSplitSearchMeta(
        splitPanes,
        splitSearchMatchCounts,
        nextSelectedPaneId,
        0
      );

      let nextIndex = 0;
      if (currentActiveMatch) {
        const mappedIndex = nextMeta.globalOrder.findIndex(
          (match) =>
            match.paneId === currentActiveMatch.paneId &&
            match.localIndex === currentActiveMatch.localIndex
        );
        if (mappedIndex >= 0) {
          nextIndex = mappedIndex;
        }
      }

      setSelectedSearchPaneId(nextSelectedPaneId);
      setSearchMatchIndex(nextIndex);
    },
    [selectedSearchPaneId, splitPanes, splitSearchMatchCounts, splitSearchMeta.activeMatch]
  );

  const closeSourcePicker = useCallback((options?: { preservePendingInsert?: boolean }) => {
    if (!options?.preservePendingInsert) {
      clearPendingInsert();
    }
    setIsSourcePickerOpen(false);
    setSourcePickerQuery("");
  }, [clearPendingInsert]);

  useEffect(() => {
    if (isSourcePickerOpen) return;
    setSourcePickerQuery("");
  }, [isSourcePickerOpen]);

  useEffect(() => {
    if (!showSplitView) return;
    setSplitSearchMatchCounts((previous) => {
      const nextEntries = Object.entries(previous).filter(([paneId]) =>
        splitPanes.some((pane) => pane.id === paneId)
      );
      if (nextEntries.length === Object.keys(previous).length) {
        return previous;
      }
      return Object.fromEntries(nextEntries);
    });
  }, [showSplitView, splitPanes]);

  useEffect(() => {
    if (!showSplitView) {
      setSelectedSearchPaneId(null);
      return;
    }
    if (!selectedSearchPaneId) return;
    if (splitPanes.some((pane) => pane.id === selectedSearchPaneId)) return;
    setSelectedSearchPaneId(null);
  }, [selectedSearchPaneId, showSplitView, splitPanes]);

  useEffect(() => {
    if (!showSplitView) return;
    setSearchMatchCount(splitSearchMeta.total);
  }, [showSplitView, splitSearchMeta.total]);

  useEffect(() => {
    if (!isSourcePickerOpen) return;
    sourcePickerInputRef.current?.focus();
    sourcePickerInputRef.current?.select();
  }, [isSourcePickerOpen]);

  useEffect(() => {
    setSearchMatchIndex((prev) => {
      const next = searchMatchCount <= 0 ? 0 : Math.min(prev, searchMatchCount - 1);
      return next === prev ? prev : next;
    });
  }, [searchMatchCount]);

  const handlePrevMatch = useCallback(() => {
    setSearchMatchIndex((prev) => {
      if (searchMatchCount <= 0) return 0;
      return (prev - 1 + searchMatchCount) % searchMatchCount;
    });
  }, [searchMatchCount]);

  const handleNextMatch = useCallback(() => {
    setSearchMatchIndex((prev) => {
      if (searchMatchCount <= 0) return 0;
      return (prev + 1) % searchMatchCount;
    });
  }, [searchMatchCount]);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        const target = event.target as HTMLElement | null;
        const isEditable =
          target &&
          (target.tagName === "INPUT" ||
            target.tagName === "TEXTAREA" ||
            target.isContentEditable);
        if (!isEditable) {
          event.preventDefault();
        }
        setSearchPanelSelectedScopes((previous) =>
          previous.length > 0 ? previous : searchInitialScopeKeys
        );
        setIsSearchPanelVisible(true);
        return;
      }
      if (!(event.metaKey || event.ctrlKey)) return;
      if (event.key.toLowerCase() !== "f") return;
      const target = event.target as Node | null;
      if (!viewRootRef.current || !target || !viewRootRef.current.contains(target)) return;
      event.preventDefault();
      setIsSearchActive(true);
    };
    const handleEnterKey = (event: KeyboardEvent) => {
      if (event.key !== "Enter") return;
      if (!isSearchActive || searchMatchCount <= 0) return;
      const target = event.target as HTMLElement | null;
      if (!viewRootRef.current || !target || !viewRootRef.current.contains(target)) return;
      const isEditable =
        target.tagName === "INPUT" ||
        target.tagName === "TEXTAREA" ||
        target.isContentEditable;
      if (isEditable) return;
      event.preventDefault();
      handleNextMatch();
    };
    window.addEventListener("keydown", handleKeyDown);
    window.addEventListener("keydown", handleEnterKey);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("keydown", handleEnterKey);
    };
  }, [handleNextMatch, isSearchActive, searchMatchCount, searchInitialScopeKeys]);

  const registerItemRef = useCallback((highlightId: string, node: HTMLDivElement | null) => {
    if (node) {
      itemRefs.current.set(highlightId, node);
    } else {
      itemRefs.current.delete(highlightId);
    }
  }, []);

  const handleHighlightColorChange = useCallback(
    (highlightId: string, colorHex: string) => {
      pendingScrollTopRef.current = textScrollRef.current?.scrollTop ?? 0;
      onHighlightColorChange?.(highlightId, colorHex);
    },
    [onHighlightColorChange]
  );

  const handleMenuSelect = useCallback(
    async (item: MoveToItemData) => {
      if (item.isNew) {
        onCreateSpace?.();
      } else if (selectedHighlightIds.length) {
        const highlightIds = [...selectedHighlightIds];
        const spaceId = item.id;
        const spaceName = item.label;
        
        // Update local state first (works even without backend)
        setSelectedHighlightIds([]);
        onMoveToSpace?.(spaceId, highlightIds);
        
        const count = highlightIds.length;
        toast.success(`${count} highlight${count !== 1 ? "s" : ""} moved to ${spaceName}`, {
          action: onNavigateToSpace
            ? {
                label: "Go to space",
                onClick: () => onNavigateToSpace(spaceId)
              }
            : undefined
        });
        
        // Try to sync with backend (non-blocking)
        try {
          const res = await fetch(
            `${normalizedApiBase}/api/spaces/${spaceId}/highlights`,
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ highlight_ids: highlightIds })
            }
          );
          if (!res.ok) {
            console.warn("[source-content] Backend sync failed, but local state updated");
          }
        } catch (err) {
          console.warn("[source-content] Backend sync failed:", err);
        }
      }
      setIsActionMenuActive(false);
      setIsActionMenuOpen(false);
    },
    [normalizedApiBase, onCreateSpace, onMoveToSpace, onNavigateToSpace, selectedHighlightIds]
  );

  const refreshClusterData = useCallback(() => {
    onRefreshClusters?.();
    onRefreshHighlights?.();
  }, [onRefreshClusters, onRefreshHighlights]);

  const insertHighlightsAfterAnchor = useCallback(
    (clusterId: string, highlightIds: string[]) => {
      if (!highlightIds.length) return;
      setListHighlights((prev) => {
        const idSet = new Set(highlightIds);
        const moving = prev.filter(
          (item) => idSet.has(item.id) && item.clusterId !== clusterId
        );
        if (!moving.length) return prev;
        const movingIdSet = new Set(moving.map((item) => item.id));
        const anchorIndex = prev.findIndex((item) => item.clusterId === clusterId);
        if (anchorIndex === -1) return prev;
        const before = prev
          .slice(0, anchorIndex + 1)
          .filter((item) => !movingIdSet.has(item.id));
        const after = prev
          .slice(anchorIndex + 1)
          .filter((item) => !movingIdSet.has(item.id));
        return [...before, ...moving, ...after];
      });
    },
    []
  );

  const handleCreateClusterFromHighlights = useCallback(
    async (highlightIds: string[], anchorHighlightId?: string) => {
      const uniqueIds = Array.from(new Set(highlightIds)).filter(Boolean);
      if (uniqueIds.length < 2) return;
      if (anchorHighlightId) {
        setListHighlights((prev) => {
          const anchorIndex = prev.findIndex((item) => item.id === anchorHighlightId);
          if (anchorIndex === -1) return prev;
          const idSet = new Set(uniqueIds);
          const anchor = prev[anchorIndex];
          const before = prev.slice(0, anchorIndex).filter((item) => !idSet.has(item.id));
          const after = prev.slice(anchorIndex + 1).filter((item) => !idSet.has(item.id));
          const rest = prev.filter(
            (item) => idSet.has(item.id) && item.id !== anchorHighlightId
          );
          return [...before, anchor, ...rest, ...after];
        });
      }
      if (onCreateClusterWithHighlights) {
        onCreateClusterWithHighlights(uniqueIds, anchorHighlightId);
        return;
      }
      try {
        const createRes = await fetch(`${normalizedApiBase}/api/clusters`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({})
        });
        if (!createRes.ok) {
          throw new Error("Create cluster failed");
        }
        const created = await createRes.json().catch(() => ({}));
        const clusterId = created?.id ? String(created.id) : "";
        if (!clusterId) {
          throw new Error("Missing cluster id");
        }
        const assignRes = await fetch(`${normalizedApiBase}/api/clusters/${clusterId}/highlights`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ highlight_ids: uniqueIds })
        });
        if (!assignRes.ok) {
          throw new Error("Assign to cluster failed");
        }
        refreshClusterData();
        toast.success("Cluster creado");
      } catch (err) {
        console.warn("[source-content] Create cluster failed", err);
        toast.error("No se pudo crear el cluster.");
      }
    },
    [normalizedApiBase, onCreateClusterWithHighlights, refreshClusterData]
  );

  const handleAssignHighlights = useCallback(
    async (clusterId: string, highlightIds: string[]) => {
      if (!highlightIds.length) return;
      if (onAssignHighlightToCluster) {
        insertHighlightsAfterAnchor(clusterId, highlightIds);
        onAssignHighlightToCluster(clusterId, highlightIds);
        return;
      }
      try {
        const res = await fetch(`${normalizedApiBase}/api/clusters/${clusterId}/highlights`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ highlight_ids: highlightIds })
        });
        if (!res.ok) {
          throw new Error("Assign to cluster failed");
        }
        insertHighlightsAfterAnchor(clusterId, highlightIds);
        refreshClusterData();
        toast.success("Highlight assigned to cluster");
      } catch (err) {
        console.warn("[source-content] Assign to cluster failed", err);
        toast.error("No se pudo asignar el highlight al cluster.");
      }
    },
    [insertHighlightsAfterAnchor, normalizedApiBase, onAssignHighlightToCluster, refreshClusterData]
  );

  const handleRemoveHighlights = useCallback(
    async (clusterId: string, highlightIds: string[]) => {
      if (!highlightIds.length) return;
      if (onRemoveHighlightFromCluster) {
        onRemoveHighlightFromCluster(clusterId, highlightIds);
        return;
      }
      try {
        const res = await fetch(`${normalizedApiBase}/api/clusters/${clusterId}/highlights`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ highlight_ids: highlightIds, remove: true })
        });
        if (!res.ok) {
          throw new Error("Remove from cluster failed");
        }
        refreshClusterData();
        toast.success("Highlight removed from cluster");
      } catch (err) {
        console.warn("[source-content] Remove from cluster failed", err);
        toast.error("No se pudo quitar el highlight del cluster.");
      }
    },
    [normalizedApiBase, onRemoveHighlightFromCluster, refreshClusterData]
  );

  const handleReorderHighlights = useCallback((newOrder: React.ReactNode[]) => {
    const tokens = newOrder
      .map((item) => {
        if (!React.isValidElement(item)) return null;
        if (item.props?.highlight?.id) return `highlight:${item.props.highlight.id}`;
        if (item.props?.cluster?.id) return `cluster:${item.props.cluster.id}`;
        return null;
      })
      .filter(Boolean) as string[];
    if (!tokens.length) return;

    setListHighlights((prev) => {
      const clusterMap = new Map<string, Slide[]>();
      prev.forEach((highlight) => {
        if (!highlight.clusterId) return;
        const list = clusterMap.get(highlight.clusterId) ?? [];
        list.push(highlight);
        clusterMap.set(highlight.clusterId, list);
      });

      const used = new Set<string>();
      const ordered: Slide[] = [];

      tokens.forEach((token) => {
        if (token.startsWith("highlight:")) {
          const id = token.replace("highlight:", "");
          if (used.has(id)) return;
          const item = prev.find((h) => h.id === id);
          if (!item) return;
          ordered.push(item);
          used.add(id);
          return;
        }
        if (token.startsWith("cluster:")) {
          const id = token.replace("cluster:", "");
          const items = clusterMap.get(id) ?? [];
          items.forEach((item) => {
            if (used.has(item.id)) return;
            ordered.push(item);
            used.add(item.id);
          });
        }
      });

      prev.forEach((item) => {
        if (used.has(item.id)) return;
        ordered.push(item);
      });

      return ordered;
    });
  }, []);

  const handleMenuOpenChange = useCallback((open: boolean) => {
    setIsActionMenuOpen(open);
    setIsActionMenuActive(open);
    if (open) {
      setActionMenuIndex(0);
    }
  }, []);

  // arXiv handlers (PRD-0905)
  const selectedHighlightTexts = useMemo(() => {
    return selectedHighlightIds
      .map((id) => displayHighlights.find((h) => h.id === id))
      .filter((h): h is Slide => !!h)
      .map((h) => h.title || "")
      .filter(Boolean);
  }, [selectedHighlightIds, displayHighlights]);

  const handleArxivResults = useCallback((results: ArxivResponse) => {
    setArxivResults(results);
    setArxivError(null);
    setArxivLoading(false);
    setShowArxivPanel(true);
  }, []);

  const handleArxivError = useCallback((error: string) => {
    setArxivError(error);
    setArxivLoading(false);
    setShowArxivPanel(true);
  }, []);

  const handleCloseArxivPanel = useCallback(() => {
    setShowArxivPanel(false);
    setArxivResults(null);
    setArxivError(null);
  }, []);

  useLayoutEffect(() => {
    if (pendingScrollTopRef.current === null) return;
    if (textScrollRef.current) {
      textScrollRef.current.scrollTop = pendingScrollTopRef.current;
    }
    pendingScrollTopRef.current = null;
  }, [highlights]);

  useEffect(() => {
    if (!activeId) return;
    const node = itemRefs.current.get(activeId);
    if (!node) return;
    node.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [activeId]);

  useEffect(() => {
    if (!resolvedSourcePdfHash) {
      setFullText("");
      setLoadError(null);
      return;
    }

    const cachedText = fullTextCacheRef.current.get(resolvedSourcePdfHash);
    if (cachedText !== undefined) {
      setFullText(cachedText);
      setLoadError(null);
      setIsLoading(false);
      return;
    }

    const prefetchedText = prefetchedTexts[resolvedSourcePdfHash];
    if (prefetchedText !== undefined) {
      setFullText(prefetchedText);
      setLoadError(prefetchedErrors[resolvedSourcePdfHash] ?? null);
      setIsLoading(Boolean(prefetchedLoading[resolvedSourcePdfHash]));
      return;
    }

    const controller = new AbortController();
    let isMounted = true;
    const load = async () => {
      setIsLoading(true);
      setLoadError(null);
      try {
        const data = await fetchSourceFullContent(resolvedSourcePdfHash, controller.signal);
        const text = extractSourceText(data);

        fullTextCacheRef.current.set(resolvedSourcePdfHash, text);

        if (isMounted) {
          setFullText(text);
        }
      } catch (err) {
        if (controller.signal.aborted) return;
        console.error('[SourceContentView] Error loading source:', err);
        const message = err instanceof Error ? err.message : "No se pudo cargar el documento.";
        if (isMounted) {
          setLoadError(message);
          setFullText("");
        }
      } finally {
        if (isMounted) setIsLoading(false);
      }
    };
    load();
    return () => {
      isMounted = false;
      controller.abort();
    };
  }, [prefetchedErrors, prefetchedLoading, prefetchedTexts, resolvedSourcePdfHash]);

  useEffect(() => {
    const pendingHashes = readerTabs
      .map((tab) => (tab.pdf_hash || "").trim())
      .filter(
        (pdfHash) =>
          Boolean(pdfHash) &&
          pdfHash !== resolvedSourcePdfHash &&
          prefetchedTexts[pdfHash] === undefined &&
          fullTextCacheRef.current.get(pdfHash) === undefined &&
          !prefetchedLoading[pdfHash]
      );

    if (!pendingHashes.length) return;

    const controllers: AbortController[] = [];
    let isMounted = true;

    pendingHashes.forEach((pdfHash) => {
      const controller = new AbortController();
      controllers.push(controller);
      setPrefetchedLoading((previous) => ({ ...previous, [pdfHash]: true }));
      setPrefetchedErrors((previous) => ({ ...previous, [pdfHash]: null }));

      void fetchSourceFullContent(pdfHash, controller.signal)
        .then((data) => {
          const text = extractSourceText(data);
          fullTextCacheRef.current.set(pdfHash, text);
          if (!isMounted) return;
          setPrefetchedTexts((previous) => ({ ...previous, [pdfHash]: text }));
        })
        .catch((error) => {
          if (controller.signal.aborted || !isMounted) return;
          const message =
            error instanceof Error ? error.message : "No se pudo cargar el documento.";
          setPrefetchedErrors((previous) => ({ ...previous, [pdfHash]: message }));
        })
        .finally(() => {
          if (!isMounted) return;
          setPrefetchedLoading((previous) => ({ ...previous, [pdfHash]: false }));
        });
    });

    return () => {
      isMounted = false;
      controllers.forEach((controller) => controller.abort());
    };
  }, [prefetchedLoading, prefetchedTexts, readerTabs, resolvedSourcePdfHash]);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;

      if (event.key === "Escape") {
        if (event.defaultPrevented) return;
        if (isSourcePickerOpen) {
          event.preventDefault();
          closeSourcePicker();
          return;
        }
        if (isSearchPanelVisible) {
          event.preventDefault();
          setIsSearchPanelVisible(false);
          return;
        }
        event.preventDefault();
        if (isActionMenuOpen || isActionMenuActive) {
          setIsActionMenuActive(false);
          setIsActionMenuOpen(false);
          return;
        }
        onClose();
        return;
      }

      if (event.defaultPrevented) return;
      const isInteractive = !!target?.closest?.(
        "input, textarea, button, select, a, [role='button'], [role='link']"
      );
      if (isInteractive || target?.isContentEditable) return;

      if (isActionMenuActive) {
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
          event.preventDefault();
          const direction = event.key === "ArrowDown" ? 1 : -1;
          setActionMenuIndex((prev) => {
            if (!menuItems.length) return 0;
            const next = prev + direction;
            if (next < 0) return menuItems.length - 1;
            if (next >= menuItems.length) return 0;
            return next;
          });
        } else if (event.key === "Enter") {
          event.preventDefault();
          const item = menuItems[actionMenuIndex];
          if (item) void handleMenuSelect(item);
        }
        return;
      }

      if (event.key === "ArrowRight") {
        event.preventDefault();
        if (!selectedHighlightIds.length) return;
        setIsActionMenuActive(true);
        setIsActionMenuOpen(true);
        setActionMenuIndex(0);
        return;
      }

      if (event.key === "Enter") {
        event.preventDefault();
        if (activeId) toggleSelectedHighlight(activeId);
        return;
      }

      if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
      event.preventDefault();

      if (!displayHighlights.length) return;
      const currentIndex = activeId
        ? displayHighlights.findIndex((highlight) => highlight.id === activeId)
        : -1;
      const nextIndex =
        event.key === "ArrowDown" ? currentIndex + 1 : currentIndex - 1;
      if (nextIndex < 0 || nextIndex >= displayHighlights.length) return;
      setActiveId(displayHighlights[nextIndex].id);
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [
    activeId,
    displayHighlights,
    handleMenuSelect,
    isActionMenuActive,
    isActionMenuOpen,
    isSearchPanelVisible,
    isSourcePickerOpen,
    menuItems,
    onClose,
    selectedHighlightIds.length,
    toggleSelectedHighlight,
    actionMenuIndex,
    closeSourcePicker,
  ]);

  const handleSearchPanelResultSelect = useCallback((highlightId: string) => {
    setActiveId(highlightId);
    setSearchPanelQuery("");
    setIsSearchPanelVisible(false);
  }, []);

  const handleSearchPanelSemanticResultSelect = useCallback(
    (result: SemanticSearchResult) => {
      const sourceHash = typeof result.metadata?.source_hash === "string"
        ? result.metadata.source_hash.trim()
        : "";
      const anchorText = result.excerpts[0]?.excerpt_text?.trim() || "";
      if (!sourceHash) return;
      onOpenSourceByHash?.(sourceHash, anchorText || undefined);
      setSearchPanelQuery("");
      setIsSearchPanelVisible(false);
    },
    [onOpenSourceByHash]
  );

  const handleShowAnnotations = useCallback(() => {
    setReaderMode("annotations");
    setIsSidebarOpen(true);
  }, []);

  const handleShowOutline = useCallback(() => {
    setReaderMode("outline");
    setIsSidebarOpen(true);
    if (!outlineResponse && outlineScope) {
      void loadOutline();
    }
  }, [loadOutline, outlineResponse, outlineScope]);

  const sidebarSummary = selectedHighlightIds.length ? (
    <ActionBar
      selectedCount={selectedHighlightIds.length}
      totalCount={displayHighlights.length}
      items={menuItems}
      isOpen={isActionMenuOpen}
      onOpenChange={handleMenuOpenChange}
      onSelectItem={handleMenuSelect}
      onToggleSelectAll={toggleSelectAll}
    />
  ) : null;

  const renderSourceSidebar = () => (
    <SourceAnnotationsSidebar
      sourceTitle={sourceLabel}
      summary={sidebarSummary ?? undefined}
      mode={isOutlineMode ? "outline" : "annotations"}
      showOutlineToggle={showOutlineToggle}
      onModeChange={(mode) => {
        if (mode === "outline") {
          handleShowOutline();
          return;
        }
        handleShowAnnotations();
      }}
      onClose={() => setIsSidebarOpen(false)}
      className="w-full max-w-none"
    >
      {isOutlineMode ? (
        <ContentList
          fullWidth
          className="w-full min-w-0 max-w-none"
          outlineMode
          outlineItems={outlineItems}
          outlineScopeLabel={outlineScopeLabel}
          outlineLoading={outlineLoading}
          outlineError={outlineError}
          outlineApproximate={Boolean(outlineResponse?.approximate)}
          outlineSourceDocumentCount={outlineSourceDocumentCount}
          outlineEmptyMessage="No se pudo construir un esquema fiable con este PDF."
          onOpenOutlineItem={(item) => {
            const pdfHash = (item.document_pdf_hash || "").trim();
            if (!pdfHash) return;
            onOpenSourceByHash?.(pdfHash, item.label);
          }}
        />
      ) : (
        <SourceHighlightList
          highlights={displayHighlights}
          activeHighlightId={activeId}
          selectedHighlightIds={selectedHighlightIds}
          onSelectHighlight={setActiveId}
          onOpenHighlightSource={onOpenHighlightSource}
          onToggleSelectHighlight={toggleSelectedHighlight}
          onRegisterItemRef={registerItemRef}
          showCount={false}
        />
      )}
    </SourceAnnotationsSidebar>
  );

  const handleToggleSplitView = useCallback(() => {
    addSplitPane(
      readerTabHashes.length ? readerTabHashes : resolvedSourcePdfHash ? [resolvedSourcePdfHash] : [],
      activeReaderHash ?? resolvedSourcePdfHash ?? null
    );
    setIsSourcePickerOpen(true);
  }, [activeReaderHash, addSplitPane, readerTabHashes, resolvedSourcePdfHash]);

  const openSourcePicker = useCallback((targetPaneId?: string | null) => {
    if (targetPaneId) {
      queueInsertIntoPane(targetPaneId);
    } else {
      clearPendingInsert();
    }
    setIsSourcePickerOpen(true);
  }, [
    clearPendingInsert,
    queueInsertIntoPane,
  ]);

  const getPaneText = useCallback(
    (pdfHash?: string | null) => {
      const normalizedHash = (pdfHash || "").trim();
      if (!normalizedHash) return "";
      if (normalizedHash === resolvedSourcePdfHash) return fullText;
      return prefetchedTexts[normalizedHash] ?? fullTextCacheRef.current.get(normalizedHash) ?? "";
    },
    [fullText, prefetchedTexts, resolvedSourcePdfHash]
  );

  const getPaneError = useCallback(
    (pdfHash?: string | null) => {
      const normalizedHash = (pdfHash || "").trim();
      if (!normalizedHash) return null;
      if (normalizedHash === resolvedSourcePdfHash) return loadError;
      return prefetchedErrors[normalizedHash] ?? null;
    },
    [loadError, prefetchedErrors, resolvedSourcePdfHash]
  );

  const getPaneLoading = useCallback(
    (pdfHash?: string | null) => {
      const normalizedHash = (pdfHash || "").trim();
      if (!normalizedHash) return false;
      if (normalizedHash === resolvedSourcePdfHash) return isLoading;
      return Boolean(prefetchedLoading[normalizedHash]);
    },
    [isLoading, prefetchedLoading, resolvedSourcePdfHash]
  );

  const renderSplitToggleButton = (className?: string) => (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      className={cn(
        "h-10 w-10 rounded-full border border-[#d4d4d4] bg-white text-[#171717] shadow-none hover:bg-[#fafafa]",
        className
      )}
      onClick={handleToggleSplitView}
      aria-label="Add split pane"
    >
      <SquareSplitHorizontal className="h-5 w-5" />
    </Button>
  );

  const getReaderTabMeta = useCallback(
    (pdfHash: string): SourceListItem => {
      const normalizedHash = pdfHash.trim();
      return (
        readerTabs.find((tab) => (tab.pdf_hash || "").trim() === normalizedHash) ??
        availableSources.find((tab) => (tab.pdf_hash || "").trim() === normalizedHash) ?? {
          pdf_hash: normalizedHash,
          source: normalizedHash,
          highlight_count: 0,
        }
      );
    },
    [availableSources, readerTabs]
  );

  const activeDraggedTabMeta = useMemo(() => {
    if (!draggedTabHash) return null;
    const tab = getReaderTabMeta(draggedTabHash);
    const pdfHash = (tab.pdf_hash || "").trim();
    const tabLabel = (tab.title || tab.source || pdfHash).trim() || pdfHash;
    return {
      pdfHash,
      label: tabLabel,
    };
  }, [draggedTabHash, getReaderTabMeta]);

  const handleSplitTabSelect = useCallback(
    (paneId: string, pdfHash: string) => {
      selectSplitTab(paneId, pdfHash);
      onActivateReaderTab?.(pdfHash);
    },
    [onActivateReaderTab, selectSplitTab]
  );

  const handleSplitTabClose = useCallback(
    (pdfHash: string) => {
      const fallbackHash = closeTabLocally(pdfHash);
      if (pdfHash && onCloseReaderTab) {
        onCloseReaderTab(pdfHash);
        if (activeReaderHash === pdfHash && fallbackHash && fallbackHash !== pdfHash) {
          onActivateReaderTab?.(fallbackHash);
        }
        return;
      }
      onClose();
    },
    [activeReaderHash, closeTabLocally, onActivateReaderTab, onClose, onCloseReaderTab]
  );

  const handleSplitDragEnd = useCallback(
    (event: Parameters<typeof finishSplitDrag>[0]) => {
      const nextOrder = finishSplitDrag(event);
      if (!nextOrder || !onReorderReaderTabs) return;
      if (
        nextOrder.length === readerTabHashes.length &&
        nextOrder.every((hash, index) => hash === readerTabHashes[index])
      ) {
        return;
      }
      onReorderReaderTabs(nextOrder);
    },
    [finishSplitDrag, onReorderReaderTabs, readerTabHashes]
  );

  return (
    <div ref={viewRootRef} className="min-h-screen bg-white">
      <div className="mx-auto w-full px-4 py-4">
        {canShowPdfStrip && (
          <div className="pt-6">
            <PdfSelectionStrip
              files={pdfFiles}
              onSelectFiles={onSelectFiles!}
              onUpload={onProcessPdfs!}
              isUploading={isPdfProcessing}
              onRemoveFile={handleRemovePdf}
            />
          </div>
        )}
        <div>
          {!hideSourcePanel ? (
            <div className="relative min-h-[calc(100vh-32px)] bg-white">
              {isSidebarOpen ? (
                <div className="absolute right-0 top-0 z-20 w-[288px]">
                  {renderSourceSidebar()}
                </div>
              ) : null}
              <div className={cn("flex min-h-[calc(100vh-32px)] flex-col gap-8", isSidebarOpen && "pr-[304px]")}>
                <div className="relative flex h-12 w-full items-center justify-center overflow-visible bg-white px-8">
                  {!showSplitView ? (
                    <GlobalSearchPanel
                      className="z-30"
                      apiBase={apiBase}
                      sourceOptions={searchPanelSourceOptions}
                      colorOptions={searchPanelColorOptions}
                      scopeOptions={searchScopeOptions}
                      selectedSources={searchPanelSelectedSources}
                      selectedColors={searchPanelSelectedColors}
                      selectedScopes={searchPanelSelectedScopes}
                      scopeDataByKey={searchPanelScopeDataByKey}
                      onResolveScope={onResolveSearchScope}
                      autoFocus={isSearchPanelVisible}
                      query={searchPanelQuery}
                      onQueryChange={setSearchPanelQuery}
                      onSelectedSourcesChange={setSearchPanelSelectedSources}
                      onSelectedColorsChange={setSearchPanelSelectedColors}
                      onSelectedScopesChange={setSearchPanelSelectedScopes}
                      searchMode={searchPanelSearchMode}
                      onSearchModeChange={setSearchPanelSearchMode}
                      onSelectResult={handleSearchPanelResultSelect}
                      onSelectSemanticResult={handleSearchPanelSemanticResultSelect}
                      floatingPane
                      onExpandedChange={setIsSearchPanelVisible}
                    />
                  ) : null}
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="absolute right-4 top-1/2 h-6 w-6 -translate-y-1/2 rounded-[6px] p-0 text-[#171717] hover:bg-transparent"
                    onClick={() => setIsSidebarOpen((current) => !current)}
                    aria-label={isSidebarOpen ? "Hide annotations sidebar" : "Show annotations sidebar"}
                  >
                    {isSidebarOpen ? (
                      <PanelRightClose className="h-4 w-4" />
                    ) : (
                      <PanelRightOpen className="h-4 w-4" />
                    )}
                  </Button>
                </div>
                {showSplitView ? (
                  <DndContext
                    sensors={sensors}
                    collisionDetection={closestCenter}
                    onDragStart={handleSplitDragStart}
                    onDragOver={handleSplitDragOver}
                    onDragEnd={handleSplitDragEnd}
                    onDragCancel={handleSplitDragCancel}
                  >
                    <ResizablePanelGroup
                      direction="horizontal"
                      className="min-h-0 w-full flex-1 overflow-hidden border-l border-[#e5e5e5]"
                    >
                      {splitPanes.flatMap((pane, index) => {
                        const activePaneHash = pane.activeHash || pane.hashes[0] || "";
                        const isFocusedPane = pane.id === focusedPaneId;
                        const isSelectedPane = pane.id === selectedSearchPaneId;
                        const paneSearchMeta = splitSearchMeta.perPane.find((item) => item.paneId === pane.id);
                        const paneMatchCount = paneSearchMeta?.count ?? 0;
                        const paneActiveMatchIndex =
                          splitSearchMeta.activeMatch?.paneId === pane.id
                            ? splitSearchMeta.activeMatch.localIndex
                            : -1;
                        const isActiveSearchPane = paneActiveMatchIndex >= 0;
                        const items: React.ReactNode[] = [
                          <ResizablePanel
                            key={`panel:${pane.id}`}
                            id={pane.id}
                            order={index + 1}
                            defaultSize={100 / splitPanes.length}
                            minSize={12}
                            className="min-w-0 overflow-hidden"
                          >
                            <SplitReaderPane
                              pane={pane}
                              paneCount={splitPanes.length}
                              focused={isFocusedPane}
                              selected={isSelectedPane}
                              onActivatePane={handleToggleSelectedSearchPane}
                              getReaderTabMeta={getReaderTabMeta}
                              onSelectTab={handleSplitTabSelect}
                              onCloseTab={handleSplitTabClose}
                              onOpenSourcePicker={openSourcePicker}
                              trailingControls={
                                <>
                                  <SourceSearch
                                    value={searchQuery}
                                    matchIndex={searchMatchIndex}
                                    matchCount={searchMatchCount}
                                    isActive={isSearchActive}
                                    onQueryChange={handleSearchQueryChange}
                                    onPrev={handlePrevMatch}
                                    onNext={handleNextMatch}
                                    onClose={handleSearchClose}
                                    onOpen={handleSearchOpen}
                                    compactWhenInactive
                                    className={cn(isSearchActive && "min-w-0 w-full max-w-[220px]")}
                                  />
                                  {renderSplitToggleButton()}
                                </>
                              }
                              paneText={getPaneText(activePaneHash)}
                              paneError={getPaneError(activePaneHash)}
                              paneLoading={getPaneLoading(activePaneHash)}
                              resolvedSourcePdfHash={resolvedSourcePdfHash}
                              displayHighlights={displayHighlights}
                              activeHighlightId={activeId}
                              searchQuery={searchQuery}
                              activeMatchIndex={paneActiveMatchIndex}
                              isSearchActiveMatch={isActiveSearchPane}
                              onMatchCountChange={(count) => {
                                setSplitSearchMatchCounts((previous) =>
                                  previous[pane.id] === count
                                    ? previous
                                    : { ...previous, [pane.id]: count }
                                );
                              }}
                              documentColors={documentColors}
                              systemColors={systemColors}
                              onHighlightColorChange={handleHighlightColorChange}
                              onCreateHighlight={onCreateHighlight}
                              onRemoveHighlight={onRemoveHighlight}
                              outlineAnchorText={outlineAnchorText}
                              outlineAnchorToken={outlineAnchorToken}
                            />
                          </ResizablePanel>,
                        ];

                        if (index < splitPanes.length - 1) {
                          items.push(
                            <ResizableHandle
                              key={`handle:${pane.id}`}
                              withHandle
                              orientation="horizontal"
                              className="bg-[#e5e5e5] after:w-2 hover:bg-[#d4d4d4]"
                            />
                          );
                        }

                        return items;
                      })}
                    </ResizablePanelGroup>
                    <DragOverlay dropAnimation={null}>
                      <SplitReaderDragOverlay label={activeDraggedTabMeta?.label} />
                    </DragOverlay>
                  </DndContext>
                ) : (
                <div className="flex h-12 w-full items-center justify-between overflow-hidden border-b border-[#e5e5e5] bg-white pl-2 pr-4 py-1">
                  <div className="flex min-w-0 flex-1 items-center overflow-hidden">
                    {readerTabs.length > 0 ? (
                      <>
                        <div className="flex min-w-0 flex-1 items-center overflow-x-auto scrollbar-hidden">
                          {readerTabs.map((tab) => {
                            const pdfHash = (tab.pdf_hash || "").trim();
                            const tabLabel = (tab.title || tab.source || pdfHash).trim() || pdfHash;
                            const isActiveTab =
                              activeReaderHash === pdfHash ||
                              (!activeReaderHash && resolvedSourcePdfHash === pdfHash);
                            return (
                              <SplitReaderTab
                                key={pdfHash || tab.source}
                                label={tabLabel}
                                isActive={isActiveTab}
                                onSelect={() => {
                                  if (pdfHash) onActivateReaderTab?.(pdfHash);
                                }}
                                onClose={() => {
                                  if (pdfHash && onCloseReaderTab) {
                                    onCloseReaderTab(pdfHash);
                                    return;
                                  }
                                  onClose();
                                }}
                              />
                            );
                          })}
                        </div>
                        <button
                          type="button"
                          onClick={() => openSourcePicker(null)}
                          className="ml-2 shrink-0 text-[#c4c4c4] transition-colors hover:text-[#a3a3a3] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/20"
                          aria-label="Open source picker"
                        >
                          <Plus className="h-4 w-4" />
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        onClick={onClose}
                        className="flex min-w-0 items-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/20"
                      >
                        <div className="flex min-w-0 items-center gap-2">
                          <span
                            className="min-w-0 truncate text-[12px] font-normal leading-6 text-black"
                            style={{ fontFamily: "Inter" }}
                          >
                            {sourceLabel}
                          </span>
                          <X className="h-4 w-4 shrink-0 text-[#737373]" />
                        </div>
                      </button>
                    )}
                  </div>
                  <div className="shrink-0 flex items-center gap-2">{renderSplitToggleButton()}</div>
                </div>
                )}
                {!showSplitView ? (
                <div className="flex w-full flex-1 flex-col items-start">
                  <div className="flex w-full items-start pt-8">
                    <div className="flex min-w-0 flex-1 flex-col items-center pt-8">
                      {selectedHighlightIds.length > 0 && (
                        <div className="mb-4 flex w-full max-w-[800px] items-center gap-2">
                          <FindRelatedArticlesButton
                            highlightTexts={selectedHighlightTexts}
                            onResults={handleArxivResults}
                            onError={handleArxivError}
                            variant="outline"
                            size="sm"
                          />
                          <span className="text-xs text-muted-foreground">
                            {selectedHighlightIds.length} highlight{selectedHighlightIds.length !== 1 ? "s" : ""} selected
                          </span>
                        </div>
                      )}
                      {showArxivPanel ? (
                        <div className="w-full max-w-[800px]">
                          <ArxivResultsPanel
                            results={arxivResults}
                            isLoading={arxivLoading}
                            error={arxivError}
                            onClose={handleCloseArxivPanel}
                          />
                        </div>
                      ) : (
                        <div
                          ref={textScrollRef}
                          className={cn(
                            "h-[calc(100vh-168px)] w-full overflow-y-auto scrollbar-hidden",
                            isTextFading && "fade-in"
                          )}
                        >
                          <SourceTextPanel
                            className="mx-auto w-[800px] max-w-full"
                            fullText={fullText}
                            highlights={displayHighlights}
                            activeHighlightId={activeId}
                            searchQuery={searchQuery}
                            activeMatchIndex={searchMatchIndex}
                            onMatchCountChange={setSearchMatchCount}
                            documentColors={documentColors}
                            systemColors={systemColors}
                            onHighlightColorChange={handleHighlightColorChange}
                            onCreateHighlight={onCreateHighlight}
                            onRemoveHighlight={onRemoveHighlight}
                            sourceLabel={sourceLabel}
                            pdfHash={resolvedSourcePdfHash}
                            isLoading={isLoading}
                            error={loadError}
                            outlineAnchorText={outlineAnchorText}
                            outlineAnchorToken={outlineAnchorToken}
                          />
                        </div>
                      )}
                    </div>
                  </div>
                </div>
                ) : null}
              </div>
            </div>
          ) : null}
          {hideSourcePanel && (
            <div className="h-[calc(100vh-120px)] w-full max-w-[704px] overflow-y-auto pt-10 scrollbar-hidden lg:w-[704px]">
              {selectedHighlightIds.length > 0 && (
                <div className="mb-4 flex items-center gap-2">
                  <FindRelatedArticlesButton
                    highlightTexts={selectedHighlightTexts}
                    onResults={handleArxivResults}
                    onError={handleArxivError}
                    variant="outline"
                    size="sm"
                  />
                  <span className="text-xs text-muted-foreground">
                    {selectedHighlightIds.length} highlight{selectedHighlightIds.length !== 1 ? "s" : ""} selected
                  </span>
                </div>
              )}
              {showArxivPanel ? (
                <ArxivResultsPanel
                  results={arxivResults}
                  isLoading={arxivLoading}
                  error={arxivError}
                  onClose={handleCloseArxivPanel}
                />
              ) : (
                <div className="flex-1 flex items-center justify-center text-muted-foreground h-full">
                  <p className="text-center text-sm">
                    {selectedHighlightIds.length > 0 
                      ? "Click 'Find related articles' to search arXiv"
                      : "Select highlights from the main view and move them to this space"}
                  </p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
      {isSourcePickerOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 py-6"
          role="dialog"
          aria-modal="true"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) {
              closeSourcePicker();
            }
          }}
        >
          <div className="w-full max-w-[520px] rounded-[12px] bg-white p-4 shadow-[0_20px_25px_-5px_rgba(0,0,0,0.1),0_8px_10px_-6px_rgba(0,0,0,0.1)]">
            <div className="flex items-center justify-between gap-4">
              <p
                className="text-[14px] font-medium leading-6 text-black"
                style={{ fontFamily: "Inter" }}
              >
                Open source
              </p>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="h-8 w-8 rounded-[8px]"
                onClick={closeSourcePicker}
                aria-label="Close source picker"
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
            <Input
              ref={sourcePickerInputRef}
              type="text"
              value={sourcePickerQuery}
              onChange={(event) => setSourcePickerQuery(event.target.value)}
              placeholder="Search sources"
              className="mt-4 h-10 rounded-[10px] border-[#e5e5e5] text-[14px] text-black focus-visible:ring-0"
              style={{ fontFamily: "Inter" }}
            />
            <div className="mt-4 max-h-[360px] overflow-y-auto">
              {filteredSourceOptions.length ? (
                <div className="flex flex-col gap-2">
                  {filteredSourceOptions.map((source) => {
                    const pdfHash = (source.pdf_hash || "").trim();
                    if (!pdfHash) return null;
                    return (
                      <button
                        key={pdfHash}
                        type="button"
                        onClick={() => {
                          onOpenAdditionalSource?.(pdfHash);
                          closeSourcePicker({ preservePendingInsert: true });
                        }}
                        className="flex w-full items-center justify-between rounded-[10px] border border-[#e5e5e5] px-3 py-3 text-left hover:bg-[#fafafa] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/20"
                      >
                        <span
                          className="min-w-0 truncate text-[12px] font-normal leading-6 text-black"
                          style={{ fontFamily: "Inter" }}
                        >
                          {source.source}
                        </span>
                        <span
                          className="shrink-0 text-[11px] font-medium leading-4 text-[#737373]"
                          style={{ fontFamily: "IBM Plex Sans" }}
                        >
                          {source.highlight_count}
                        </span>
                      </button>
                    );
                  })}
                </div>
              ) : (
                <p
                  className="text-[12px] font-normal leading-6 text-[#737373]"
                  style={{ fontFamily: "Inter" }}
                >
                  No sources available.
                </p>
              )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
};

export default SourceContentView;
