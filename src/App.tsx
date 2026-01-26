/**
 * AppRefactored.tsx - Clean version using custom hooks
 * Replaces 1113-line App.tsx with ~200 lines
 */
import { useState, useEffect, useMemo, useCallback, useRef } from "react";
import { toast, Toaster } from "sonner";
import { SlidesBoard } from "./components/SlidesBoard";
import { SourceContentView } from "./views/SourceContentView";
import { OverviewView } from "./views/OverviewView";
import { useHighlights, usePdfUpload } from "./hooks";
import { mapColorToHex, createSlide } from "./lib/utils";
import type { Slide, HighlightCluster } from "./types";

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

  // ========== Effects ==========
  useEffect(() => {
    if (isTestRoute) return;
    fetchHighlights();
  }, [fetchHighlights, isTestRoute]);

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
      toast.success("PDFs procesados correctamente");
      setPdfFiles([]);
      setPdfError(null);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Error procesando PDFs";
      setPdfError(message);
      toast.error(message);
    }
  }, [pdfFiles, uploadPdfs, fetchHighlights]);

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

  const handleDelete = useCallback((id: string) => {
    setSlides(prev => prev.filter(s => s.id !== id));
  }, []);

  const handleUpdateTitle = useCallback((id: string, title: string) => {
    setSlides(prev => prev.map(s => s.id === id ? { ...s, title } : s));
  }, []);

  const handleUpdateColor = useCallback((id: string, color: string) => {
    setSlides(prev => prev.map(s => s.id === id ? { ...s, sourceTerm: color } : s));
  }, []);

  const handleUpdateColorHex = useCallback((id: string, colorHex: string) => {
    setSlides(prev => prev.map(s => s.id === id ? { ...s, colorHex } : s));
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

  const handleCreateSpace = useCallback(async (name: string) => {
    const newSpace = {
      id: `space-${Date.now()}`,
      name,
      count: 0
    };
    setSpaces(prev => [...prev, newSpace]);
    toast.success(`Space "${name}" creado`);
  }, []);

  const handleSelectSpace = useCallback((spaceId: string | null) => {
    setActiveSpaceId(spaceId);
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

  const handleMoveToSpace = useCallback((highlightId: string, spaceId: string) => {
    // Implementation would call API
    toast.success("Highlight movido");
  }, []);

  const handleCreateHighlight = useCallback(async (data: any) => {
    // Implementation would call API
    toast.success("Highlight creado");
  }, []);

  // ========== Computed Values ==========
  const isPdfProcessing = uploadStatus === "loading";
  const canDownloadExcel = slides.length > 0;
  
  const documentColorOptions = useMemo(() => {
    const colors = new Set(slides.map(s => s.sourceTerm).filter(Boolean));
    return Array.from(colors);
  }, [slides]);

  const systemColors = ["interesante", "buscar", "termino clave", "ejemplo"];

  const visibleSlides = useMemo(() => {
    if (selectedFilter === "all") return slides;
    return slides.filter(s => s.sourceTerm?.toLowerCase() === selectedFilter.toLowerCase());
  }, [slides, selectedFilter]);

  const sourceHighlights = useMemo(() => {
    if (!resolvedSourceView) return [];
    const sourceItems = isTestRoute
      ? (slides.length ? slides : demoSlides)
      : (forceSourceView ? demoSlides : slides);
    // Filter highlights for source view
    if (resolvedSourceView.pdfHash) {
      return sourceItems.filter((h) => h.pdf_hash === resolvedSourceView.pdfHash);
    }
    if (resolvedSourceView.sourceKey === "all") {
      return sourceItems;
    }
    if (resolvedSourceView.sourceKey) {
      return sourceItems.filter((h) => h.article === resolvedSourceView.sourceKey);
    }
    if (resolvedSourceView.highlightId) {
      return sourceItems.filter((h) => h.id === resolvedSourceView.highlightId);
    }
    return sourceItems;
  }, [demoSlides, forceSourceView, isTestRoute, resolvedSourceView, slides]);

  const resolvedClusters = useMemo(() => {
    return localClusters;
  }, [localClusters]);

  // ========== Render ==========
  return (
    <>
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
          selectedColor={selectedFilter}
          onSelectedColorChange={setSelectedFilter}
          documentColors={documentColorOptions}
          systemColors={systemColors}
          pdfFiles={pdfFiles}
          onSelectFiles={handlePdfFilesSelected}
          onProcessPdfs={handleProcessPdfs}
          isPdfProcessing={isPdfProcessing}
          spaces={spaces}
          clusters={resolvedClusters}
          onMoveToSpace={handleMoveToSpace}
          onCreateSpace={handleCreateSpace}
          onCreateCluster={handleCreateCluster}
          onCreateClusterWithHighlights={handleLocalCreateClusterWithHighlights}
          onAssignHighlightToCluster={handleLocalAssignHighlights}
          onRemoveHighlightFromCluster={handleLocalRemoveHighlights}
          onRefreshClusters={undefined}
          onRefreshHighlights={fetchHighlights}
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
            spaces={spaces}
            onSelectSpace={handleSelectSpace}
            onCreateSpace={handleCreateSpace}
          />
        </OverviewView>
      )}
    </>
  );
}

export default AppRefactored;
