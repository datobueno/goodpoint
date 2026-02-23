/**
 * AppRefactored.tsx - Clean version using custom hooks
 * Replaces 1113-line App.tsx with ~200 lines
 */
import { useState, useEffect, useMemo, useCallback, useRef } from "react";
import { FileText, Files } from "lucide-react";
import { toast, Toaster } from "sonner";
import { SlidesBoard } from "./components/SlidesBoard";
import { SourceContentView } from "./views/SourceContentView";
import { OverviewView } from "./views/OverviewView";
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarInset,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSkeleton,
  SidebarProvider,
  SidebarTrigger
} from "./components/ui/sidebar";
import { useHighlights, usePdfUpload } from "./hooks";
import { createHighlight, deleteHighlight, fetchSourceList, updateHighlightColor } from "./lib/api";
import { mapColorToHex as mapColorNameToHex } from "./lib/colorMap";
import { mapColorToHex, createSlide } from "./lib/utils";
import type { Slide, HighlightCluster, SourceListItem } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

type SourceViewState = {
  highlightId: string | null;
  sourceKey: string;
  pdfHash?: string;
};

type MagicStatus = {
  state: "idle" | "loading" | "success" | "error" | "abort";
  message?: string;
  description?: string;
  highlights?: Array<{ id: string; text: string; color: string; score?: number }>;
};

function AppRefactored() {
  // ========== Hooks ==========
  const { highlights, fetchHighlights: loadHighlights } = useHighlights();
  const { uploadPdfs, status: uploadStatus, progress, reset: resetUpload } = usePdfUpload();

  // ========== Local State ==========
  const [slides, setSlides] = useState<Slide[]>([]);
  const [sources, setSources] = useState<SourceListItem[]>([]);
  const [sourcesLoading, setSourcesLoading] = useState(false);
  const [sourcesError, setSourcesError] = useState<string | null>(null);
  const [pdfFiles, setPdfFiles] = useState<File[]>([]);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [uploadedPdfHash, setUploadedPdfHash] = useState<string | null>(null);
  const [sourceView, setSourceView] = useState<SourceViewState | null>(null);
  const [forceSourceView, setForceSourceView] = useState(() => {
    if (typeof window === "undefined") return false;
    return new URLSearchParams(window.location.search).get("view") === "source";
  });
  const [selectedFilter, setSelectedFilter] = useState("all");
  const [magicStatuses, setMagicStatuses] = useState<Record<string, MagicStatus>>({});
  const [spaces, setSpaces] = useState<Array<{ id: string; name: string; count: number }>>([]);
  const [activeSpaceId, setActiveSpaceId] = useState<string | null>(null);
  const isTestRoute = typeof window !== "undefined" && window.location.pathname === "/test";
  const [localClusters, setLocalClusters] = useState<HighlightCluster[]>([]);
  const localClusterIndex = useRef(1);
  const [pendingDeleteIds, setPendingDeleteIds] = useState<string[]>([]);
  const pendingDeleteTimersRef = useRef<Record<string, number>>({});
  const DELETE_TOAST_DURATION_MS = 5000;

  const demoSlides = useMemo<Slide[]>(() => {
    const createdAt = new Date().toISOString();
    return Array.from({ length: 10 }, (_, index) => ({
      id: `demo-slide-${index + 1}`,
      title: `Demo highlight ${index + 1}`,
      sourceTerm: index % 2 === 0 ? "interesante" : "término clave",
      createdAt,
      article: "Demo source",
      embedding_text: "This is a demo highlight excerpt for SourceContentView.",
      color_hex: index % 2 === 0 ? "#FFD400" : "#5FB236"
    }));
  }, []);

  const fetchHighlights = useCallback(async () => {
    try {
      await loadHighlights();
    } catch (err) {
      toast.error("Error cargando highlights");
    }
  }, [loadHighlights]);

  const fetchSources = useCallback(async () => {
    setSourcesLoading(true);
    setSourcesError(null);
    try {
      const data = await fetchSourceList();
      const items = Array.isArray(data?.sources) ? data.sources : [];
      const normalized = items
        .map((item) => ({
          pdf_hash: item.pdf_hash ?? null,
          source: String(item.source || "").trim(),
          highlight_count: Number(item.highlight_count || 0)
        }))
        .filter((item) => item.source && item.pdf_hash);
      setSources(normalized);
    } catch (err) {
      setSources([]);
      setSourcesError(err instanceof Error ? err.message : "Error cargando sources");
    } finally {
      setSourcesLoading(false);
    }
  }, []);

  // Store space assignments to apply after slides load
  const [spaceAssignments, setSpaceAssignments] = useState<Record<string, string[]>>({});

  // Fetch spaces from backend
  const fetchSpaces = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/spaces`);
      if (!res.ok) return;
      const data = await res.json();
      if (data.spaces) {
        const spacesData = data.spaces.map((s: any) => ({
          id: s.id,
          name: s.name,
          count: s.count || 0
        }));
        setSpaces(spacesData);
        
        // Fetch highlight assignments for each space
        const assignments: Record<string, string[]> = {};
        for (const space of spacesData) {
          try {
            const assignRes = await fetch(`${API_BASE}/api/spaces/${space.id}/highlights`);
            if (!assignRes.ok) continue;
            const assignData = await assignRes.json();
            const highlightIds = assignData.highlight_ids || [];
            if (highlightIds.length > 0) {
              assignments[space.id] = highlightIds;
            }
          } catch (err) {
            console.warn(`[App] Failed to fetch highlights for space ${space.id}:`, err);
          }
        }
        setSpaceAssignments(assignments);
      }
    } catch (err) {
      console.warn("[App] Failed to fetch spaces:", err);
    }
  }, []);

  // ========== Effects ==========
  useEffect(() => {
    if (isTestRoute) {
      fetchSources();
      return;
    }
    fetchHighlights();
    fetchSpaces();
    fetchSources();
  }, [fetchHighlights, fetchSpaces, fetchSources, isTestRoute]);

  useEffect(() => {
    if (!isTestRoute) return;
    setSlides((prev) => (prev.length ? prev : demoSlides));
  }, [demoSlides, isTestRoute]);

  // Convert highlights to slides when they load
  useEffect(() => {
    if (highlights.length > 0) {
      const newSlides = highlights.map((h, idx) => ({
        id: h.id || `slide-${idx}`,
        title: h.text || "Sin título",
        sourceTerm: h.color || "Sin color",
        createdAt: new Date().toISOString(),
        article: h.article,
        pdf_hash: h.pdf_hash,
        page: h.page,
        lineStart: h.lineStart,
        lineEnd: h.lineEnd,
        positionConfidence: h.positionConfidence,
        embedding_text: h.embedding_text,
        color_hex: h.color_hex || h.colorHex || mapColorToHex(h.color),
        isParagraphStart: h.isParagraphStart,
        paragraph: h.paragraph,
        highlight_parts: h.highlight_parts,
        clusterId: undefined,
        clusterName: undefined,
        clusterColor: undefined
      }));
      setSlides(newSlides);
    }
  }, [highlights]);

  // Apply space assignments to slides after both are loaded
  useEffect(() => {
    if (!slides.length || !Object.keys(spaceAssignments).length) return;
    
    // Check if any slides need updating
    const needsUpdate = Object.entries(spaceAssignments).some(([spaceId, highlightIds]) =>
      highlightIds.some(hId => {
        const slide = slides.find(s => s.id === hId);
        return slide && !slide.spaceIds?.includes(spaceId);
      })
    );
    
    if (!needsUpdate) return;
    
    setSlides(prev => prev.map(slide => {
      const slideSpaceIds: string[] = [];
      Object.entries(spaceAssignments).forEach(([spaceId, highlightIds]) => {
        if (highlightIds.includes(slide.id)) {
          slideSpaceIds.push(spaceId);
        }
      });
      if (!slideSpaceIds.length) return slide;
      const currentSpaceIds = slide.spaceIds || [];
      const newSpaceIds = [...new Set([...currentSpaceIds, ...slideSpaceIds])];
      if (newSpaceIds.length === currentSpaceIds.length) return slide;
      return { ...slide, spaceIds: newSpaceIds };
    }));
  }, [slides.length, spaceAssignments]);

  // ========== Handlers ==========
  const handleProcessPdfs = useCallback(async () => {
    if (!pdfFiles.length) return;

    // Validations
    const maxFiles = 10;
    const maxBytes = 25 * 1024 * 1024;

    if (pdfFiles.length > maxFiles) {
      setPdfError(`Máximo ${maxFiles} PDFs. Seleccionaste ${pdfFiles.length}.`);
      return;
    }

    for (const file of pdfFiles) {
      if (file.size > maxBytes) {
        setPdfError(`${file.name} excede 25MB`);
        return;
      }
    }

    try {
      const result = await uploadPdfs(pdfFiles);
      console.log('[App] Upload result:', result);
      
      // Extraer pdf_hash del resultado
      const pdfHash = result?.pdf_hash || result?.data?.pdf_hash || result?.[0]?.pdf_hash;
      console.log('[App] Extracted pdf_hash:', pdfHash);
      
      if (pdfHash) {
        setUploadedPdfHash(pdfHash);
      }
      
      await fetchHighlights();
      await fetchSources();
      toast.success("PDFs procesados correctamente");
      setPdfFiles([]);
      setPdfError(null);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Error procesando PDFs";
      setPdfError(message);
      toast.error(message);
    }
  }, [pdfFiles, uploadPdfs, fetchHighlights, fetchSources]);

  const handlePdfFilesSelected = useCallback((files: File[]) => {
    setPdfFiles(files);
    setPdfError(null);
  }, []);

  const handlePdfError = useCallback((message: string | null) => {
    setPdfError(message);
  }, []);

  const handleOpenSourceView = useCallback((slide: Slide) => {
    const pdfHash = slide.pdf_hash;
    const key = pdfHash || slide.article || slide.id;
    setSourceView({
      highlightId: slide.id,
      sourceKey: key,
      pdfHash
    });
  }, []);

  const handleCloseSourceView = useCallback(() => {
    if (forceSourceView) {
      setForceSourceView(false);
      return;
    }
    setSourceView(null);
  }, [forceSourceView]);

  const handleCloseSourcePanel = useCallback(() => {
    if (isTestRoute) {
      window.location.pathname = "/";
      return;
    }
    handleCloseSourceView();
  }, [handleCloseSourceView, isTestRoute]);

  const handleSelectAllSources = useCallback(() => {
    if (forceSourceView) {
      setForceSourceView(false);
    }
    setSourceView(null);
  }, [forceSourceView]);

  const handleSelectSource = useCallback(
    (source: SourceListItem) => {
      if (!source.pdf_hash) {
        handleSelectAllSources();
        return;
      }
      if (forceSourceView) {
        setForceSourceView(false);
      }
      setSourceView({
        highlightId: null,
        sourceKey: source.source,
        pdfHash: source.pdf_hash
      });
    },
    [forceSourceView, handleSelectAllSources]
  );

  const testSourceView = useMemo<SourceViewState | null>(() => {
    if (!isTestRoute) return null;
    if (uploadedPdfHash) {
      const match = slides.find((slide) => slide.pdf_hash === uploadedPdfHash);
      return {
        highlightId: match?.id ?? null,
        sourceKey: match?.article || "all",
        pdfHash: uploadedPdfHash
      };
    }
    const sourceItems = slides.length ? slides : demoSlides;
    const first = sourceItems[0];
    if (!first) {
      return {
        highlightId: null,
        sourceKey: "all",
        pdfHash: undefined
      };
    }
    return {
      highlightId: first.id,
      sourceKey: first.article || "all",
      pdfHash: first.pdf_hash
    };
  }, [demoSlides, isTestRoute, slides, uploadedPdfHash]);

  const resolvedSourceView = useMemo<SourceViewState | null>(() => {
    if (isTestRoute) return testSourceView;
    if (!forceSourceView) return sourceView;
    const first = demoSlides[0];
    if (!first) return sourceView;
    return {
      highlightId: first.id,
      sourceKey: "demo",
      pdfHash: undefined
    };
  }, [demoSlides, forceSourceView, isTestRoute, sourceView, testSourceView]);

  const activeSourceHash = resolvedSourceView?.pdfHash ?? null;
  const isAllSourcesActive = !resolvedSourceView;

  const handleDelete = useCallback((id: string) => {
    setSlides(prev => prev.filter(s => s.id !== id));
  }, []);

  const handleUpdateTitle = useCallback((id: string, title: string) => {
    setSlides(prev => prev.map(s => s.id === id ? { ...s, title } : s));
  }, []);

  const handleUpdateColor = useCallback((id: string, color: string) => {
    setSlides(prev => prev.map(s => s.id === id ? { ...s, sourceTerm: color } : s));
  }, []);

  const handleReorder = useCallback((activeId: string, overId: string) => {
    setSlides(prev => {
      const oldIndex = prev.findIndex(s => s.id === activeId);
      const newIndex = prev.findIndex(s => s.id === overId);
      if (oldIndex === -1 || newIndex === -1) return prev;
      const newSlides = [...prev];
      const [removed] = newSlides.splice(oldIndex, 1);
      newSlides.splice(newIndex, 0, removed);
      return newSlides;
    });
  }, []);

  const handleRefreshHighlights = useCallback(() => {
    void fetchHighlights();
    void fetchSources();
  }, [fetchHighlights, fetchSources]);

  const handleDownloadExcel = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/download-excel`);
      if (!response.ok) throw new Error("Error descargando Excel");
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "highlights.xlsx";
      a.click();
      window.URL.revokeObjectURL(url);
      toast.success("Excel descargado");
    } catch (err) {
      toast.error("Error descargando Excel");
    }
  }, []);

  const handleMagicClick = useCallback(async (slideId: string) => {
    setMagicStatuses(prev => ({ ...prev, [slideId]: { state: "loading" } }));
    
    try {
      // Simulate magic API call
      await new Promise(resolve => setTimeout(resolve, 1000));
      setMagicStatuses(prev => ({ 
        ...prev, 
        [slideId]: { state: "success", message: "Completado" } 
      }));
    } catch (err) {
      setMagicStatuses(prev => ({ 
        ...prev, 
        [slideId]: { state: "error", message: "Error" } 
      }));
    }
  }, []);

  const handleCreateSpace = useCallback(async (name?: string) => {
    const spaceName = name?.trim() || undefined;
    try {
      // Call backend to create space and get the proper ID
      const res = await fetch(`${API_BASE}/api/spaces`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: spaceName })
      });
      if (!res.ok) {
        throw new Error("Failed to create space");
      }
      const newSpace = await res.json();
      const spaceId = newSpace.id;
      const finalName = newSpace.name;
      
      setSpaces(prev => [...prev, { id: spaceId, name: finalName, count: 0 }]);
      toast.success(`Space "${finalName}" created`, {
        action: {
          label: "Go to space",
          onClick: () => {
            setActiveSpaceId(spaceId);
            setSourceView({
              highlightId: null,
              sourceKey: `space:${spaceId}`,
              pdfHash: undefined
            });
          }
        }
      });
    } catch (err) {
      console.error("[App] Failed to create space:", err);
      toast.error("Failed to create space");
    }
  }, []);

  const handleSelectSpace = useCallback((spaceId: string) => {
    // Open a view showing the space's highlights
    setActiveSpaceId(spaceId);
    setSourceView({
      highlightId: null,
      sourceKey: `space:${spaceId}`,
      pdfHash: undefined
    });
  }, []);

  const handleCreateCluster = useCallback(
    async (name?: string) => {
      const nextIndex = localClusterIndex.current;
      localClusterIndex.current += 1;
      const clusterName = (name || "").trim() || `Cluster ${nextIndex}`;
      const nextCluster: HighlightCluster = {
        id: `local-${nextIndex}`,
        name: clusterName,
        color: "#D1D1D1"
      };
      setLocalClusters((prev) => [...prev, nextCluster]);
      toast.success("Cluster creado");
    },
    []
  );

  const handleLocalCreateClusterWithHighlights = useCallback(
    (highlightIds: string[], anchorHighlightId?: string) => {
      void anchorHighlightId;
      const nextIndex = localClusterIndex.current;
      localClusterIndex.current += 1;
      const nextCluster: HighlightCluster = {
        id: `local-${nextIndex}`,
        name: `Cluster ${nextIndex}`,
        color: "#D1D1D1"
      };
      setLocalClusters((prev) => [...prev, nextCluster]);
      setSlides((prev) => {
        const idSet = new Set(highlightIds);
        return prev.map((slide) =>
          idSet.has(slide.id)
            ? {
                ...slide,
                clusterId: nextCluster.id,
                clusterName: nextCluster.name,
                clusterColor: nextCluster.color
              }
            : slide
        );
      });
    },
    []
  );

  const handleLocalAssignHighlights = useCallback(
    (clusterId: string, highlightIds: string[]) => {
      const cluster = localClusters.find((item) => item.id === clusterId);
      const clusterName = cluster?.name ?? "Cluster";
      const clusterColor = cluster?.color ?? "#D1D1D1";
      setSlides((prev) => {
        const idSet = new Set(highlightIds);
        return prev.map((slide) =>
          idSet.has(slide.id)
            ? { ...slide, clusterId, clusterName, clusterColor }
            : slide
        );
      });
    },
    [localClusters]
  );

  const handleLocalRemoveHighlights = useCallback((_clusterId: string, highlightIds: string[]) => {
    setSlides((prev) =>
      prev.map((slide) =>
        highlightIds.includes(slide.id)
          ? { ...slide, clusterId: undefined, clusterName: undefined, clusterColor: undefined }
          : slide
      )
    );
  }, []);

  const handleMoveToSpace = useCallback((spaceId: string, highlightIds: string[]) => {
    // Update slides to include this space in their spaceIds
    // (counts are computed automatically in spacesWithCounts)
    setSlides((prev) =>
      prev.map((slide) => {
        if (!highlightIds.includes(slide.id)) return slide;
        const currentSpaceIds = slide.spaceIds || [];
        if (currentSpaceIds.includes(spaceId)) return slide;
        return { ...slide, spaceIds: [...currentSpaceIds, spaceId] };
      })
    );
  }, []);

  const handleCreateHighlight = useCallback(
    async (data: any) => {
      try {
        await createHighlight(data);
        toast.success("Highlight creado");
        await Promise.all([fetchHighlights(), fetchSources()]);
      } catch (err) {
        toast.error("No se pudo crear el highlight");
      }
    },
    [fetchHighlights, fetchSources]
  );

  const handleRemoveHighlight = useCallback(
    (id: string) => {
      if (!id) return;
      setPendingDeleteIds((prev) => (prev.includes(id) ? prev : [...prev, id]));
      const existingTimeout = pendingDeleteTimersRef.current[id];
      if (existingTimeout) {
        window.clearTimeout(existingTimeout);
      }
      const timeoutId = window.setTimeout(async () => {
        try {
          await deleteHighlight(id);
          await Promise.all([fetchHighlights(), fetchSources()]);
        } catch (err) {
          toast.error("No se pudo eliminar el highlight");
        } finally {
          setPendingDeleteIds((prev) => prev.filter((hid) => hid !== id));
          delete pendingDeleteTimersRef.current[id];
        }
      }, DELETE_TOAST_DURATION_MS);
      pendingDeleteTimersRef.current[id] = timeoutId;
      toast.success("Highlight eliminado", {
        duration: DELETE_TOAST_DURATION_MS,
        action: {
          label: "Undo",
          onClick: () => {
            window.clearTimeout(timeoutId);
            delete pendingDeleteTimersRef.current[id];
            setPendingDeleteIds((prev) => prev.filter((hid) => hid !== id));
          }
        }
      });
    },
    [DELETE_TOAST_DURATION_MS, fetchHighlights, fetchSources]
  );

  // ========== Computed Values ==========
  const isPdfProcessing = uploadStatus === "loading";
  const canDownloadExcel = slides.length > 0;
  
  const documentColorOptions = useMemo(() => {
    const colors = new Set(slides.map(s => s.sourceTerm).filter(Boolean));
    return Array.from(colors);
  }, [slides]);

  const systemColors = ["interesante", "buscar", "termino clave", "ejemplo"];
  const colorPalette = useMemo(
    () => (documentColorOptions.length ? documentColorOptions : systemColors),
    [documentColorOptions, systemColors]
  );

  const resolveColorNameFromHex = useCallback(
    (hex: string) => {
      const normalized = hex.trim().toLowerCase();
      if (!normalized) return "";
      const match = colorPalette.find(
        (color) => {
          const name = color.trim().toLowerCase();
          if (name === "sin color") return false;
          const resolvedHex = mapColorNameToHex(color).toLowerCase();
          if (resolvedHex === "#ffd400" && name !== "interesante") return false;
          return resolvedHex === normalized;
        }
      );
      return match || "";
    },
    [colorPalette]
  );

  const handleUpdateColorHex = useCallback(
    async (id: string, colorHex: string) => {
      const colorName = resolveColorNameFromHex(colorHex);
      if (!colorName) {
        toast.error("Color no permitido");
        return;
      }
      setSlides((prev) =>
        prev.map((slide) =>
          slide.id === id
            ? { ...slide, sourceTerm: colorName, color_hex: colorHex, colorHex }
            : slide
        )
      );
      try {
        await updateHighlightColor(id, colorName);
        await fetchHighlights();
      } catch (err) {
        toast.error("No se pudo actualizar el color");
        await fetchHighlights();
      }
    },
    [fetchHighlights, resolveColorNameFromHex]
  );

  const visibleSlides = useMemo(() => {
    if (selectedFilter === "all") return slides;
    return slides.filter(s => s.sourceTerm?.toLowerCase() === selectedFilter.toLowerCase());
  }, [slides, selectedFilter]);

  const sourceHighlights = useMemo(() => {
    if (!resolvedSourceView) return [];
    const sourceItems = isTestRoute
      ? (slides.length ? slides : demoSlides)
      : (forceSourceView ? demoSlides : slides);
    let filtered = sourceItems;

    // Filter highlights for source view
    if (resolvedSourceView.pdfHash) {
      filtered = filtered.filter((h) => h.pdf_hash === resolvedSourceView.pdfHash);
    } else if (resolvedSourceView.sourceKey?.startsWith("space:")) {
      const spaceId = resolvedSourceView.sourceKey.replace("space:", "");
      filtered = filtered.filter((h) => h.spaceIds?.includes(spaceId));
    } else if (resolvedSourceView.sourceKey === "all") {
      filtered = filtered;
    } else if (resolvedSourceView.sourceKey) {
      filtered = filtered.filter((h) => h.article === resolvedSourceView.sourceKey);
    } else if (resolvedSourceView.highlightId) {
      filtered = filtered.filter((h) => h.id === resolvedSourceView.highlightId);
    }

    if (pendingDeleteIds.length) {
      const pendingSet = new Set(pendingDeleteIds);
      filtered = filtered.filter((h) => !pendingSet.has(h.id));
    }
    return filtered;
  }, [demoSlides, forceSourceView, isTestRoute, pendingDeleteIds, resolvedSourceView, slides]);

  const resolvedClusters = useMemo(() => {
    return localClusters;
  }, [localClusters]);

  // Compute space counts from slides to ensure accuracy
  const spacesWithCounts = useMemo(() => {
    return spaces.map((space) => {
      const count = slides.filter((slide) => slide.spaceIds?.includes(space.id)).length;
      return { ...space, count };
    });
  }, [spaces, slides]);

  // Determine if this is a space view and get the space name
  const isSpaceView = resolvedSourceView?.sourceKey?.startsWith("space:");
  const activeSpace = useMemo(() => {
    if (!isSpaceView || !resolvedSourceView?.sourceKey) return null;
    const spaceId = resolvedSourceView.sourceKey.replace("space:", "");
    return spacesWithCounts.find(s => s.id === spaceId) ?? null;
  }, [isSpaceView, resolvedSourceView?.sourceKey, spacesWithCounts]);

  // ========== Render ==========
  return (
    <SidebarProvider defaultOpen>
      <Sidebar collapsible="icon">
        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupLabel>Sources</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                <SidebarMenuItem>
                  <SidebarMenuButton
                    isActive={isAllSourcesActive}
                    tooltip="Todos"
                    onClick={handleSelectAllSources}
                  >
                    <Files />
                    <span>Todos</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                {sourcesLoading ? (
                  <>
                    {Array.from({ length: 4 }).map((_, index) => (
                      <SidebarMenuItem key={`source-skeleton-${index}`}>
                        <SidebarMenuSkeleton showIcon />
                      </SidebarMenuItem>
                    ))}
                  </>
                ) : sources.length ? (
                  sources.map((source) => (
                    <SidebarMenuItem key={source.pdf_hash || source.source}>
                      <SidebarMenuButton
                        isActive={activeSourceHash === source.pdf_hash}
                        tooltip={source.source}
                        onClick={() => handleSelectSource(source)}
                      >
                        <FileText />
                        <span>{source.source}</span>
                      </SidebarMenuButton>
                      <SidebarMenuBadge>{source.highlight_count}</SidebarMenuBadge>
                    </SidebarMenuItem>
                  ))
                ) : (
                  <SidebarMenuItem>
                    <SidebarMenuButton disabled tooltip="Sin sources">
                      <FileText />
                      <span>Sin sources</span>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                )}
              </SidebarMenu>
              {sourcesError ? (
                <div className="px-2 text-xs text-muted-foreground">{sourcesError}</div>
              ) : null}
            </SidebarGroupContent>
          </SidebarGroup>
        </SidebarContent>
      </Sidebar>
      <SidebarInset>
        <div className="flex h-12 items-center gap-2 border-b border-border/60 px-4">
          <SidebarTrigger />
          <span className="text-xs text-muted-foreground">Fuentes</span>
        </div>
        <Toaster />
        {resolvedSourceView ? (
          <SourceContentView
            apiBase={API_BASE}
            highlights={sourceHighlights}
            activeHighlightId={resolvedSourceView.highlightId}
            uploadedPdfHash={uploadedPdfHash}
            onClose={handleCloseSourcePanel}
            onHighlightColorChange={handleUpdateColorHex}
            onCreateHighlight={handleCreateHighlight}
            onRemoveHighlight={handleRemoveHighlight}
            selectedColor={selectedFilter}
            onSelectedColorChange={setSelectedFilter}
            documentColors={documentColorOptions}
            systemColors={systemColors}
            pdfFiles={pdfFiles}
            onSelectFiles={handlePdfFilesSelected}
            onProcessPdfs={handleProcessPdfs}
            isPdfProcessing={isPdfProcessing}
            spaces={spacesWithCounts}
            clusters={resolvedClusters}
            onMoveToSpace={handleMoveToSpace}
            onCreateSpace={handleCreateSpace}
            onCreateCluster={handleCreateCluster}
            onCreateClusterWithHighlights={handleLocalCreateClusterWithHighlights}
            onAssignHighlightToCluster={handleLocalAssignHighlights}
            headerTitle={activeSpace?.name}
            hideSourcePanel={isSpaceView}
            onRemoveHighlightFromCluster={handleLocalRemoveHighlights}
            onRefreshClusters={undefined}
            onRefreshHighlights={handleRefreshHighlights}
            onNavigateToSpace={handleSelectSpace}
          />
        ) : (
          <OverviewView>
            <SlidesBoard
              slides={visibleSlides}
              apiBase={API_BASE}
              pdfFiles={pdfFiles}
              pdfError={pdfError}
              onDelete={handleDelete}
              onUpdateTitle={handleUpdateTitle}
              onUpdateColor={handleUpdateColor}
              onUpdateColorHex={handleUpdateColorHex}
              onReorder={handleReorder}
              onMagicClick={(slide) => handleMagicClick(slide.id)}
              onDownloadExcel={handleDownloadExcel}
              canDownloadExcel={canDownloadExcel}
              isExcelDownloading={false}
              excelError={null}
              magicStatuses={magicStatuses}
              onPdfFilesSelected={handlePdfFilesSelected}
              onPdfError={handlePdfError}
              onProcessPdfs={handleProcessPdfs}
              onRetryPdfs={!isPdfProcessing && pdfFiles.length > 0 ? handleProcessPdfs : undefined}
              importError={null}
              isImporting={isPdfProcessing}
              isLoading={isPdfProcessing}
              availableColors={documentColorOptions}
              documentColors={documentColorOptions}
              systemColors={systemColors}
              selectedFilter={selectedFilter}
              onSelectedFilterChange={setSelectedFilter}
              onOpenSourceView={handleOpenSourceView}
              spaces={spacesWithCounts}
              onSelectSpace={handleSelectSpace}
              onCreateSpace={handleCreateSpace}
            />
          </OverviewView>
        )}
      </SidebarInset>
    </SidebarProvider>
  );
}

export default AppRefactored;
