import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { CreateHighlightPayload, HighlightCluster, Slide } from "../types";
import { cn } from "../lib/utils";
import {
  buildNormalizedIndexMap,
  findMatchInNormalized,
  normalizeForMatch
} from "../lib/highlightSegments";
import { PdfSelectionStrip } from "../components/PdfSelectionStrip";
import { ColorPickerFilter } from "../components/ColorPickerFilter";
import { ContentList } from "../components/ContentList";
import type { MoveToItemData } from "../components/MoveToDropdown";
import { SourceContentToolbar } from "../components/SourceContentToolbar";
import { SourceTextPanel } from "../components/SourceTextPanel";
import { SourceSearch } from "../components/SourceSearch";
import { ActionBar } from "../components/ActionBar";
import { FindRelatedArticlesButton } from "../components/FindRelatedArticlesButton";
import { ArxivResultsPanel } from "../components/ArxivResultsPanel";
import { fetchSourceFullContent, ArxivResponse } from "../lib/api";

type SourceContentViewProps = {
  apiBase: string;
  highlights: Slide[];
  activeHighlightId?: string | null;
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
};

type DocumentStructure = {
  pages?: Array<{
    blocks?: Array<{
      lines?: Array<{
        spans?: Array<{ text?: string }>;
      }>;
    }>;
  }>;
};

const extractFullText = (structure: DocumentStructure | null) => {
  if (!structure?.pages?.length) return "";
  const lines: string[] = [];
  structure.pages.forEach((page, pageIndex) => {
    page.blocks?.forEach((block) => {
      block.lines?.forEach((line) => {
        const lineText = (line.spans || [])
          .map((span) => span.text || "")
          .join("");
        lines.push(lineText);
      });
      lines.push("");
    });
    if (pageIndex < structure.pages!.length - 1) {
      lines.push("");
    }
  });
  return lines.join("\n").replace(/\n{3,}/g, "\n\n").trim();
};

export const SourceContentView: React.FC<SourceContentViewProps> = (props) => {
  const {
    apiBase,
    highlights,
    activeHighlightId,
    uploadedPdfHash,
    onClose,
    onHighlightColorChange,
    onCreateHighlight,
    onRemoveHighlight,
    selectedColor,
    onSelectedColorChange,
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
    onNavigateToSpace
  } = props;
  const [fullText, setFullText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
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
  const [isTextFading, setIsTextFading] = useState(false);
  const viewRootRef = useRef<HTMLDivElement | null>(null);
  const itemRefs = useRef<Map<string, HTMLDivElement>>(new Map());
  const textScrollRef = useRef<HTMLDivElement | null>(null);
  const pendingScrollTopRef = useRef<number | null>(null);


  const normalizedApiBase = useMemo(() => apiBase.replace(/\/$/, ""), [apiBase]);
  const sourcePdfHash = useMemo(
    () => {
      // Priorizar el hash subido manualmente
      if (uploadedPdfHash) {
        console.log('[SourceContentView] Using uploadedPdfHash:', uploadedPdfHash);
        return uploadedPdfHash;
      }
      
      // Fallback: buscar en highlights
      if (highlights.length > 0) {
        console.log('[SourceContentView] First highlight keys:', Object.keys(highlights[0]));
        console.log('[SourceContentView] First highlight full:', JSON.stringify(highlights[0], null, 2));
      }
      const hash = highlights.find((item) => item.pdf_hash)?.pdf_hash;
      console.log('[SourceContentView] sourcePdfHash from highlights:', hash, 'highlights count:', highlights.length);
      return hash;
    },
    [highlights, uploadedPdfHash]
  );
  const sourceLabel = useMemo(() => {
    const source = highlights.find((item) => (item.article || "").trim())?.article || "";
    return source.trim() || sourcePdfHash || "Sin fuente";
  }, [highlights, sourcePdfHash]);
  const canShowPdfStrip = Boolean(onSelectFiles && onProcessPdfs);
  const handleRemovePdf = useCallback(
    (index: number) => {
      if (!onSelectFiles) return;
      const nextFiles = pdfFiles.filter((_, idx) => idx !== index);
      onSelectFiles(nextFiles);
    },
    [onSelectFiles, pdfFiles]
  );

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
  }, [handleNextMatch, isSearchActive, searchMatchCount]);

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
    if (!sourcePdfHash) {
      setFullText("");
      setLoadError(null);
      return;
    }
    const controller = new AbortController();
    let isMounted = true;
    const load = async () => {
      setIsLoading(true);
      setLoadError(null);
      try {
        console.log('[SourceContentView] Loading source content for hash:', sourcePdfHash);
        const data = await fetchSourceFullContent(sourcePdfHash);
        console.log('[SourceContentView] Loaded source content:', data);
        
        // Extraer texto de la nueva estructura: pages[].blocks[].text
        const text = data.content?.pages
          ?.map((page: any) =>
            page.blocks?.map((block: any) => block.text).join("\n\n") || ""
          )
          .join("\n\n\n") || "";
        
        console.log('[SourceContentView] Extracted text length:', text.length);
        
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
  }, [sourcePdfHash]);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.defaultPrevented) return;
      const target = event.target as HTMLElement | null;
      const isInteractive = !!target?.closest?.(
        "input, textarea, button, select, a, [role='button'], [role='link']"
      );
      if (isInteractive || target?.isContentEditable) return;

      if (event.key === "Escape") {
        event.preventDefault();
        if (isActionMenuOpen || isActionMenuActive) {
          setIsActionMenuActive(false);
          setIsActionMenuOpen(false);
          return;
        }
        onClose();
        return;
      }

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
    menuItems,
    onClose,
    selectedHighlightIds.length,
    toggleSelectedHighlight,
    actionMenuIndex
  ]);

  const toolbarActions = selectedHighlightIds.length ? (
    <ActionBar
      selectedCount={selectedHighlightIds.length}
      totalCount={displayHighlights.length}
      items={menuItems}
      isOpen={isActionMenuOpen}
      onOpenChange={handleMenuOpenChange}
      onSelectItem={handleMenuSelect}
      onToggleSelectAll={toggleSelectAll}
    />
  ) : (
    <span
      className="text-[12px] font-medium leading-[16px] text-black"
      style={{ fontFamily: "IBM Plex Sans" }}
    >
      {displayHighlights.length} highlights
    </span>
  );

  return (
    <div ref={viewRootRef} className="min-h-screen bg-white">
      <div className="mx-auto w-full max-w-[1224px] px-4">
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
        <div className="mt-8 flex flex-col gap-10 lg:flex-row lg:items-start">
          <div className="flex h-[calc(100vh-120px)] w-full max-w-[392px] flex-col pt-10 lg:w-[392px]">
            <SourceContentToolbar
              onClose={onClose}
              className="relative z-[2] w-full"
              actions={toolbarActions}
            />
            <div
              className="mt-[24px] text-[21px] leading-[30px] text-black"
              style={{ fontFamily: "\"Playfair Display\", serif" }}
            >
              {headerLabel}
            </div>
            <div className="mt-[24px] flex-1 overflow-x-hidden overflow-y-auto scrollbar-hidden">
              <div className="flex flex-col gap-12">
                <ContentList
                  enableClustering
                  enableDragReorder
                  fullWidth
                  className="w-full min-w-0 max-w-none"
                  clusters={clusters}
                  highlights={displayHighlights}
                  searchQuery={searchQuery}
                  activeHighlightId={activeId}
                  selectedHighlightIds={selectedHighlightIds}
                  onSelectHighlight={setActiveId}
                  onToggleSelectHighlight={toggleSelectedHighlight}
                  onAssignHighlight={handleAssignHighlights}
                  onRemoveHighlight={handleRemoveHighlights}
                  onCreateClusterWithHighlights={handleCreateClusterFromHighlights}
                  onReorder={handleReorderHighlights}
                  onRegisterHighlightRef={registerItemRef}
                  onArxivResults={handleArxivResults}
                  onArxivError={handleArxivError}
                />
              </div>
            </div>
          </div>
          {!hideSourcePanel && (
            <aside className="flex w-full justify-center border-black/10 py-2 lg:w-[80px] lg:border-x lg:px-[10px] lg:py-10">
              <ColorPickerFilter
                documentColors={documentColors}
                systemColors={systemColors}
                selectedColor={selectedColor}
                onSelectColor={onSelectedColorChange}
              />
            </aside>
          )}
          {!hideSourcePanel && (
            <div
              ref={textScrollRef}
              className={cn(
                "h-[calc(100vh-120px)] w-full max-w-[704px] overflow-y-auto pt-10 scrollbar-hidden lg:w-[704px]",
                isTextFading && "fade-in"
              )}
            >
              <div className="sticky top-0 z-10 bg-white pb-4">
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
                />
              </div>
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
                <SourceTextPanel
                  className="w-full"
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
                  pdfHash={sourcePdfHash}
                  isLoading={isLoading}
                  error={loadError}
                />
              )}
            </div>
          )}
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
    </div>
  );
};

export default SourceContentView;
