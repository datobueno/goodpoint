import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { CreateHighlightPayload, HighlightCluster, Slide } from "../types";
import { cn } from "../lib/utils";
import {
  buildNormalizedIndexMap,
  findMatchInNormalized,
  normalizeForMatch
} from "../lib/highlightSegments";
import { ColorPickerFilter } from "./ColorPickerFilter";
import { ClusterContentView } from "./ClusterContentView";
import type { MoveToItemData } from "./MoveToDropdown";
import { SourceContentToolbar } from "./SourceContentToolbar";
import { SourceTextPanel } from "./SourceTextPanel";
import { ActionBar } from "./ActionBar";

type SourceContentViewProps = {
  apiBase: string;
  highlights: Slide[];
  activeHighlightId?: string | null;
  onClose: () => void;
  onHighlightColorChange?: (highlightId: string, colorHex: string) => void;
  onCreateHighlight?: (payload: CreateHighlightPayload) => Promise<void> | void;
  selectedColor: string;
  onSelectedColorChange: (color: string) => void;
  documentColors: string[];
  systemColors: string[];
  spaces?: Array<{ id: string; name: string; count?: number }>;
  clusters?: HighlightCluster[];
  onMoveToSpace?: (spaceId: string, highlightIds: string[]) => void;
  onCreateSpace?: (name?: string) => void;
  onCreateCluster?: (name?: string) => void;
  onRefreshClusters?: () => void;
  onRefreshHighlights?: () => void;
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
    onClose,
    onHighlightColorChange,
    onCreateHighlight,
    selectedColor,
    onSelectedColorChange,
    documentColors,
    systemColors,
    spaces = [],
    clusters = [],
    onMoveToSpace,
    onCreateSpace,
    onRefreshClusters,
    onRefreshHighlights
  } = props;
  const [fullText, setFullText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [activeId, setActiveId] = useState<string | null>(
    activeHighlightId ?? highlights[0]?.id ?? null
  );
  const [selectedHighlightIds, setSelectedHighlightIds] = useState<string[]>([]);
  const [isActionMenuOpen, setIsActionMenuOpen] = useState(false);
  const [isActionMenuActive, setIsActionMenuActive] = useState(false);
  const [actionMenuIndex, setActionMenuIndex] = useState(0);
  const [viewMode] = useState<"clusters" | "highlights">("clusters");
  const [isTextFading, setIsTextFading] = useState(false);
  const itemRefs = useRef<Map<string, HTMLDivElement>>(new Map());
  const textScrollRef = useRef<HTMLDivElement | null>(null);
  const pendingScrollTopRef = useRef<number | null>(null);

  const normalizedApiBase = useMemo(() => apiBase.replace(/\/$/, ""), [apiBase]);
  const sourcePdfHash = useMemo(
    () => highlights.find((item) => item.pdf_hash)?.pdf_hash,
    [highlights]
  );
  const sourceLabel = useMemo(() => {
    const source = highlights.find((item) => (item.article || "").trim())?.article || "";
    return source.trim() || sourcePdfHash || "Sin fuente";
  }, [highlights, sourcePdfHash]);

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

  const activeHighlight = useMemo(() => {
    if (!activeId) return null;
    return orderedHighlights.find((highlight) => highlight.id === activeId) ?? null;
  }, [activeId, orderedHighlights]);

  const headerLabel = useMemo(() => {
    const clusterId = activeHighlight?.clusterId;
    const clusterLabel =
      activeHighlight?.clusterName ||
      (clusterId ? clusters.find((cluster) => cluster.id === clusterId)?.name : null) ||
      clusterId;
    return (clusterLabel || sourceLabel).trim();
  }, [activeHighlight, clusters, sourceLabel]);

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
      if (prev.length === orderedHighlights.length) {
        return [];
      }
      return orderedHighlights.map((h) => h.id);
    });
  }, [orderedHighlights]);

  useEffect(() => {
    if (!activeHighlightId) return;
    const exists = orderedHighlights.some((highlight) => highlight.id === activeHighlightId);
    if (exists) {
      setActiveId(activeHighlightId);
    }
  }, [activeHighlightId, orderedHighlights]);

  useEffect(() => {
    if (!orderedHighlights.length) {
      setActiveId(null);
      return;
    }
    const exists = activeId && orderedHighlights.some((highlight) => highlight.id === activeId);
    if (!exists) {
      setActiveId(orderedHighlights[0].id);
    }
  }, [activeId, orderedHighlights]);

  useEffect(() => {
    if (!orderedHighlights.length) {
      setSelectedHighlightIds([]);
      return;
    }
    setSelectedHighlightIds((prev) =>
      prev.filter((id) => orderedHighlights.some((highlight) => highlight.id === id))
    );
  }, [orderedHighlights]);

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
        try {
          const res = await fetch(
            `${normalizedApiBase}/api/spaces/${item.id}/highlights`,
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ highlight_ids: highlightIds })
            }
          );
          if (!res.ok) {
            throw new Error("Move to space failed");
          }
          setSelectedHighlightIds([]);
          onMoveToSpace?.(item.id, highlightIds);
          const count = highlightIds.length;
          toast.success(`${count} highlights moved to ${item.label}`);
        } catch (err) {
          console.warn("[source-content] Move to space failed", err);
        }
      }
      setIsActionMenuActive(false);
      setIsActionMenuOpen(false);
    },
    [normalizedApiBase, onCreateSpace, onMoveToSpace, selectedHighlightIds]
  );

  const refreshClusterData = useCallback(() => {
    onRefreshClusters?.();
    onRefreshHighlights?.();
  }, [onRefreshClusters, onRefreshHighlights]);

  const handleCreateClusterFromHighlights = useCallback(
    async (highlightIds: string[]) => {
      const uniqueIds = Array.from(new Set(highlightIds)).filter(Boolean);
      if (uniqueIds.length < 2) return;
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
    [normalizedApiBase, refreshClusterData]
  );

  const handleAssignHighlights = useCallback(
    async (clusterId: string, highlightIds: string[]) => {
      if (!highlightIds.length) return;
      try {
        const res = await fetch(`${normalizedApiBase}/api/clusters/${clusterId}/highlights`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ highlight_ids: highlightIds })
        });
        if (!res.ok) {
          throw new Error("Assign to cluster failed");
        }
        refreshClusterData();
        toast.success("Highlight assigned to cluster");
      } catch (err) {
        console.warn("[source-content] Assign to cluster failed", err);
        toast.error("No se pudo asignar el highlight al cluster.");
      }
    },
    [normalizedApiBase, refreshClusterData]
  );

  const handleRemoveHighlights = useCallback(
    async (clusterId: string, highlightIds: string[]) => {
      if (!highlightIds.length) return;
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
    [normalizedApiBase, refreshClusterData]
  );

  const handleMenuOpenChange = useCallback((open: boolean) => {
    setIsActionMenuOpen(open);
    setIsActionMenuActive(open);
    if (open) {
      setActionMenuIndex(0);
    }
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
        const res = await fetch(
          `${normalizedApiBase}/api/document/${sourcePdfHash}/full-structure`,
          { signal: controller.signal }
        );
        if (!res.ok) {
          throw new Error("No se pudo cargar el documento.");
        }
        const data = (await res.json()) as DocumentStructure;
        const text = extractFullText(data);
        if (isMounted) {
          setFullText(text);
        }
      } catch (err) {
        if (controller.signal.aborted) return;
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
  }, [normalizedApiBase, sourcePdfHash]);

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

      if (!orderedHighlights.length) return;
      const currentIndex = activeId
        ? orderedHighlights.findIndex((highlight) => highlight.id === activeId)
        : -1;
      const nextIndex =
        event.key === "ArrowDown" ? currentIndex + 1 : currentIndex - 1;
      if (nextIndex < 0 || nextIndex >= orderedHighlights.length) return;
      setActiveId(orderedHighlights[nextIndex].id);
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [
    activeId,
    orderedHighlights,
    handleMenuSelect,
    isActionMenuActive,
    isActionMenuOpen,
    menuItems,
    onClose,
    selectedHighlightIds.length,
    toggleSelectedHighlight,
    actionMenuIndex
  ]);

  const toolbarActions = viewMode === "highlights"
    ? (
      selectedHighlightIds.length ? (
        <ActionBar
          selectedCount={selectedHighlightIds.length}
          totalCount={highlights.length}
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
          {highlights.length} highlights
        </span>
      )
    )
    : (
      <span
        className="text-[12px] font-medium leading-[16px] text-black"
        style={{ fontFamily: "IBM Plex Sans" }}
      >
        {orderedHighlights.length} highlights
      </span>
    );

  return (
    <div className="min-h-screen bg-white">
      <div className="mx-auto flex w-full max-w-[1224px]">
        <aside className="hidden w-[80px] border-r border-black/10 px-[10px] pt-20 lg:flex lg:justify-center">
          <ColorPickerFilter
            documentColors={documentColors}
            systemColors={systemColors}
            selectedColor={selectedColor}
            onSelectColor={onSelectedColorChange}
          />
        </aside>
        <main className="flex-1">
          <div className="mt-6 flex lg:hidden">
            <ColorPickerFilter
              documentColors={documentColors}
              systemColors={systemColors}
              selectedColor={selectedColor}
              onSelectColor={onSelectedColorChange}
            />
          </div>
          <div className="mt-8 flex flex-col gap-12 lg:flex-row lg:items-start lg:gap-[128px]">
            <div className="flex h-[calc(100vh-80px)] w-full max-w-[392px] flex-col pt-20 lg:w-[392px]">
              <SourceContentToolbar
                onClose={onClose}
                className="relative z-[2] w-full"
                actions={toolbarActions}
              />
              <div
                className="mt-[24px] text-[21px] leading-[30px] text-black"
                style={{ fontFamily: "Playfair Display" }}
              >
                {headerLabel}
              </div>
              <div className="mt-[24px] flex-1 overflow-y-auto scrollbar-hidden">
                <ClusterContentView
                  className="w-[423px] -ml-[15.5px]"
                  clusters={clusters}
                  highlights={orderedHighlights}
                  activeHighlightId={activeId}
                  onSelectHighlight={setActiveId}
                  onAssignHighlight={handleAssignHighlights}
                  onRemoveHighlight={handleRemoveHighlights}
                  onCreateClusterWithHighlights={handleCreateClusterFromHighlights}
                  onRegisterHighlightRef={registerItemRef}
                />
              </div>
            </div>
            <div
              ref={textScrollRef}
              className={cn(
                "h-[calc(100vh-80px)] w-full max-w-[704px] overflow-y-auto pt-20 scrollbar-hidden lg:w-[704px]",
                isTextFading && "fade-in"
              )}
            >
              <SourceTextPanel
                className="w-full"
                fullText={fullText}
                highlights={orderedHighlights}
                activeHighlightId={activeId}
                documentColors={documentColors}
                systemColors={systemColors}
                onHighlightColorChange={handleHighlightColorChange}
                onCreateHighlight={onCreateHighlight}
                sourceLabel={sourceLabel}
                pdfHash={sourcePdfHash}
                isLoading={isLoading}
                error={loadError}
              />
            </div>
          </div>
        </main>
      </div>
    </div>
  );
};

export default SourceContentView;
