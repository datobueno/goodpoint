/**
 * AppRefactored.tsx - Clean version using custom hooks
 * Replaces 1113-line App.tsx with ~200 lines
 */
import { startTransition, useState, useEffect, useMemo, useCallback, useRef } from "react";
import { FileText, Files } from "lucide-react";
import { toast, Toaster } from "sonner";
import { SourceContentView } from "./views/SourceContentView";
import type { SearchScopeData, SearchScopeOption } from "./components/HighlightsSearchPanel";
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
  SidebarSeparator,
  SidebarProvider,
  SidebarTrigger
} from "./components/ui/sidebar";
import { type HighlightItem, normalizeHighlight, useHighlights, usePdfUpload, useZoteroLibrary } from "./hooks";
import {
  createHighlight,
  deleteHighlight,
  fetchHighlights as fetchHighlightsApi,
  fetchSourceList,
  ingestSemanticSourceSummaries,
  loadZoteroCollectionHighlights,
  materializeZoteroItem,
  updateHighlightColor
} from "./lib/api";
import { mapColorToHex as mapColorNameToHex } from "./lib/colorMap";
import { mapColorToHex } from "./lib/utils";
import type {
  Slide,
  HighlightCluster,
  SourceListItem,
  ZoteroCollectionNode,
  ZoteroItemNode,
  ZoteroTreeNode,
} from "./types";
import { ZoteroConnectionCard } from "./components/ZoteroConnectionCard";
import { ZoteroSidebarTree } from "./components/ZoteroSidebarTree";

const RAW_API_BASE = (import.meta.env.VITE_API_BASE ?? "").toString().trim();
const shouldIgnoreConfiguredBase = (base: string) => {
  if (!base) return false;
  if (typeof window === "undefined") return false;
  const isAppLocalhost =
    window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
  const isBaseLocalhost = /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(base);
  return !isAppLocalhost && isBaseLocalhost;
};
const API_BASE = shouldIgnoreConfiguredBase(RAW_API_BASE) ? "" : RAW_API_BASE;
const apiUrl = (path: string) => (API_BASE ? `${API_BASE}${path}` : path);

type SourceViewState = {
  highlightId: string | null;
  sourceKey: string;
  pdfHash?: string;
  outlineAnchorText?: string;
  outlineAnchorToken?: number;
};

type ReaderTab = SourceListItem;

const ALL_SOURCES_VIEW: SourceViewState = {
  highlightId: null,
  sourceKey: "all",
};

const findZoteroCollection = (
  nodes: ZoteroTreeNode[],
  collectionKey: string
): ZoteroCollectionNode | null => {
  for (const node of nodes) {
    if (node.type !== "collection") continue;
    if (node.key === collectionKey) return node;
    const nested = findZoteroCollection(node.children, collectionKey);
    if (nested) return nested;
  }
  return null;
};

const listZoteroCollections = (nodes: ZoteroTreeNode[]): SearchScopeOption[] => {
  const collections: SearchScopeOption[] = [];

  const visit = (branch: ZoteroTreeNode[]) => {
    branch.forEach((node) => {
      if (node.type !== "collection") return;
      collections.push({
        key: `folder:${node.key}`,
        label: node.name,
      });
      visit(node.children);
    });
  };

  visit(nodes);
  return collections;
};

const buildZoteroCollectionItemKeyIndex = (collection: ZoteroCollectionNode) => {
  const index = new Map<string, Set<string>>();

  const visit = (node: ZoteroCollectionNode): Set<string> => {
    const itemKeys = new Set<string>();

    node.children.forEach((child) => {
      if (child.type === "item") {
        itemKeys.add(child.key);
        return;
      }

      const childItemKeys = visit(child);
      childItemKeys.forEach((itemKey) => itemKeys.add(itemKey));
    });

    index.set(node.key, itemKeys);
    return itemKeys;
  };

  visit(collection);
  return index;
};

const mapHighlightToSlide = (highlight: HighlightItem, fallbackIndex: number): Slide => ({
  id: highlight.id || `slide-${fallbackIndex}`,
  title: highlight.text || "Sin título",
  sourceTerm: highlight.color || "Sin color",
  createdAt: new Date().toISOString(),
  article: highlight.article,
  pdf_hash: highlight.pdf_hash,
  zotero_item_key: highlight.zotero_item_key,
  zotero_attachment_key: highlight.zotero_attachment_key,
  page: highlight.page,
  lineStart: highlight.lineStart,
  lineEnd: highlight.lineEnd,
  positionConfidence: highlight.positionConfidence,
  embedding_text: highlight.embedding_text,
  color_hex: highlight.colorHex || mapColorToHex(highlight.color),
  isParagraphStart: highlight.isParagraphStart,
  paragraph: highlight.paragraph,
  highlight_parts: highlight.highlight_parts,
  clusterId: undefined,
  clusterName: undefined,
  clusterColor: undefined
});

const mapHighlightsToSlides = (items: HighlightItem[]): Slide[] =>
  items.map((item, index) => mapHighlightToSlide(item, index));

const cloneSlides = (items: Slide[]): Slide[] =>
  items.map((item) => ({
    ...item,
    highlight_parts: item.highlight_parts ? [...item.highlight_parts] : undefined,
    spaceIds: item.spaceIds ? [...item.spaceIds] : undefined,
  }));

const mergeSlidesById = (existing: Slide[], incoming: Slide[]) => {
  if (!incoming.length) return existing;

  const nextById = new Map(existing.map((slide) => [slide.id, slide]));
  incoming.forEach((slide) => {
    const current = nextById.get(slide.id);
    nextById.set(slide.id, current ? { ...current, ...slide } : slide);
  });

  const unseen = incoming.filter((slide) => !existing.some((current) => current.id === slide.id));
  const mergedExisting = existing.map((slide) => nextById.get(slide.id) || slide);
  return unseen.length ? [...mergedExisting, ...unseen] : mergedExisting;
};

const applySpaceAssignmentsToSlides = (
  items: Slide[],
  spaceAssignments: Record<string, string[]>
): Slide[] => {
  if (!items.length || !Object.keys(spaceAssignments).length) return items;

  const highlightSpaces = new Map<string, string[]>();
  Object.entries(spaceAssignments).forEach(([spaceId, highlightIds]) => {
    highlightIds.forEach((highlightId) => {
      const existing = highlightSpaces.get(highlightId);
      if (existing) {
        if (!existing.includes(spaceId)) {
          existing.push(spaceId);
        }
        return;
      }
      highlightSpaces.set(highlightId, [spaceId]);
    });
  });

  let hasChanges = false;
  const nextItems = items.map((item) => {
    const assignedSpaceIds = highlightSpaces.get(item.id);
    if (!assignedSpaceIds?.length) return item;

    const currentSpaceIds = item.spaceIds || [];
    const mergedSpaceIds = Array.from(new Set([...currentSpaceIds, ...assignedSpaceIds]));
    if (mergedSpaceIds.length === currentSpaceIds.length) {
      return item;
    }

    hasChanges = true;
    return { ...item, spaceIds: mergedSpaceIds };
  });

  return hasChanges ? nextItems : items;
};

function AppRefactored() {
  // ========== Hooks ==========
  const { highlights, fetchHighlights: loadHighlights } = useHighlights();
  const { uploadPdfs, status: uploadStatus } = usePdfUpload();
  const zotero = useZoteroLibrary();
  const didAutoOpenInitialSourceRef = useRef(false);

  // ========== Local State ==========
  const [slides, setSlides] = useState<Slide[]>([]);
  const [sourceViewSlides, setSourceViewSlides] = useState<Slide[] | null>(null);
  const [sources, setSources] = useState<SourceListItem[]>([]);
  const [sourcesLoading, setSourcesLoading] = useState(false);
  const [sourcesError, setSourcesError] = useState<string | null>(null);
  const [pdfFiles, setPdfFiles] = useState<File[]>([]);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [uploadedPdfHash, setUploadedPdfHash] = useState<string | null>(null);
  const [sourceView, setSourceView] = useState<SourceViewState>(ALL_SOURCES_VIEW);
  const [readerTabs, setReaderTabs] = useState<ReaderTab[]>([]);
  const [forceSourceView, setForceSourceView] = useState(() => {
    if (typeof window === "undefined") return false;
    return new URLSearchParams(window.location.search).get("view") === "source";
  });
  const [selectedFilter, setSelectedFilter] = useState("all");
  const [spaces, setSpaces] = useState<Array<{ id: string; name: string; count: number }>>([]);
  const [, setActiveSpaceId] = useState<string | null>(null);
  const isTestRoute = typeof window !== "undefined" && window.location.pathname === "/test";
  const [localClusters, setLocalClusters] = useState<HighlightCluster[]>([]);
  const localClusterIndex = useRef(1);
  const [pendingDeleteIds, setPendingDeleteIds] = useState<string[]>([]);
  const [selectedZoteroCollectionKey, setSelectedZoteroCollectionKey] = useState<string | null>(null);
  const [selectedZoteroItemKey, setSelectedZoteroItemKey] = useState<string | null>(null);
  const pendingDeleteTimersRef = useRef<Record<string, number>>({});
  const sourceSlidesCacheRef = useRef<Map<string, Slide[]>>(new Map());
  const zoteroCollectionSlidesCacheRef = useRef<Map<string, Slide[]>>(new Map());
  const semanticPrefetchStartedRef = useRef(false);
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

  useEffect(() => {
    if (semanticPrefetchStartedRef.current) return;
    semanticPrefetchStartedRef.current = true;
    void ingestSemanticSourceSummaries({
      forceRebuild: false,
      apiBase: API_BASE,
    }).catch((error) => {
      const message = error instanceof Error ? error.message : "";
      if (message.includes("in progress") || message.includes("progreso")) {
        return;
      }
      console.warn("[semantic_search_v2] Background summary prefetch enqueue failed:", error);
    });
  }, []);

  const fetchHighlights = useCallback(async () => {
    try {
      await loadHighlights();
      sourceSlidesCacheRef.current.clear();
    } catch (err) {
      toast.error("Error cargando highlights");
    }
  }, [loadHighlights]);

  const updateSlideCollections = useCallback((updater: (items: Slide[]) => Slide[]) => {
    setSlides((previous) => updater(previous));
    setSourceViewSlides((previous) => (previous ? updater(previous) : previous));
  }, []);

  const mergeSlidesIntoState = useCallback((incoming: Slide[]) => {
    if (!incoming.length) return;
    setSlides((previous) => mergeSlidesById(previous, incoming));
    setSourceViewSlides((previous) => (previous ? mergeSlidesById(previous, incoming) : previous));
  }, []);

  const seedZoteroCollectionCaches = useCallback((collection: ZoteroCollectionNode, items: Slide[]) => {
    const descendantIndex = buildZoteroCollectionItemKeyIndex(collection);
    descendantIndex.forEach((itemKeys, collectionKey) => {
      if (!itemKeys.size) {
        zoteroCollectionSlidesCacheRef.current.set(collectionKey, []);
        return;
      }

      const filteredSlides = items.filter((slide) => {
        const itemKey = (slide.zotero_item_key || "").trim();
        return itemKey ? itemKeys.has(itemKey) : false;
      });
      zoteroCollectionSlidesCacheRef.current.set(collectionKey, cloneSlides(filteredSlides));
    });
  }, []);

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
      const res = await fetch(apiUrl("/api/spaces"));
      if (!res.ok) return;
      const data = await res.json();
      if (data.spaces) {
        const spacesData = data.spaces.map((s: any) => ({
          id: s.id,
          name: s.name,
          count: s.count || 0
        }));
        setSpaces(spacesData);

        const assignmentEntries = await Promise.all(
          spacesData.map(async (space: { id: string }) => {
            try {
              const assignRes = await fetch(apiUrl(`/api/spaces/${space.id}/highlights`));
              if (!assignRes.ok) return null;
              const assignData = await assignRes.json();
              const highlightIds = Array.isArray(assignData.highlight_ids) ? assignData.highlight_ids : [];
              return highlightIds.length ? [space.id, highlightIds] as const : null;
            } catch (err) {
              console.warn(`[App] Failed to fetch highlights for space ${space.id}:`, err);
              return null;
            }
          })
        );

        const assignments = assignmentEntries.reduce<Record<string, string[]>>((accumulator, entry) => {
          if (!entry) return accumulator;
          const [spaceId, highlightIds] = entry;
          accumulator[spaceId] = highlightIds;
          return accumulator;
        }, {});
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
      const newSlides = applySpaceAssignmentsToSlides(mapHighlightsToSlides(highlights), spaceAssignments);
      startTransition(() => {
        setSlides(newSlides);
      });
      return;
    }
    setSlides([]);
  }, [highlights, spaceAssignments]);

  useEffect(() => {
    if (!Object.keys(spaceAssignments).length) return;
    setSlides((previous) => applySpaceAssignmentsToSlides(previous, spaceAssignments));
    setSourceViewSlides((previous) =>
      previous ? applySpaceAssignmentsToSlides(previous, spaceAssignments) : previous
    );
  }, [spaceAssignments]);

  useEffect(() => {
    if (!sourceView?.sourceKey?.startsWith("zotero:") || !sourceViewSlides) {
      return;
    }
    const collectionKey = sourceView.sourceKey.replace("zotero:", "");
    const activeCollection = findZoteroCollection(zotero.tree?.nodes ?? [], collectionKey);
    if (!activeCollection) {
      zoteroCollectionSlidesCacheRef.current.set(collectionKey, cloneSlides(sourceViewSlides));
      return;
    }
    seedZoteroCollectionCaches(activeCollection, sourceViewSlides);
  }, [seedZoteroCollectionCaches, sourceView?.sourceKey, sourceViewSlides, zotero.tree?.nodes]);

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
      // Extraer pdf_hash del resultado
      const pdfHash = result?.pdf_hash || result?.data?.pdf_hash || result?.[0]?.pdf_hash;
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

  const buildReaderTab = useCallback(
    (pdfHash: string, fallbackSource?: string): ReaderTab => {
      const normalizedHash = pdfHash.trim();
      const matchedSource = sources.find((source) => source.pdf_hash === normalizedHash);
      return {
        pdf_hash: normalizedHash,
        source: matchedSource?.source || (fallbackSource || "").trim() || normalizedHash,
        highlight_count:
          matchedSource?.highlight_count ??
          slides.filter((slide) => slide.pdf_hash === normalizedHash).length,
        title: matchedSource?.title ?? null,
        year: matchedSource?.year ?? null,
        metadata_status: matchedSource?.metadata_status ?? null,
      };
    },
    [slides, sources]
  );

  const handleCloseSourceView = useCallback(() => {
    if (forceSourceView) {
      setReaderTabs([]);
      setForceSourceView(false);
      return;
    }
    setReaderTabs([]);
    setSourceViewSlides(null);
    setSourceView(ALL_SOURCES_VIEW);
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
    setReaderTabs([]);
    setSelectedZoteroCollectionKey(null);
    setSelectedZoteroItemKey(null);
    setSourceViewSlides(null);
    setSourceView(ALL_SOURCES_VIEW);
  }, [forceSourceView]);

  const activateReaderSource = useCallback(
    (
      pdfHash: string,
      options?: {
        outlineAnchorText?: string;
        preserveTabs?: boolean;
        highlightId?: string | null;
        fallbackSource?: string;
      }
    ) => {
      const normalizedHash = pdfHash.trim();
      if (!normalizedHash) return;
      if (forceSourceView) {
        setForceSourceView(false);
      }
      setSelectedZoteroCollectionKey(null);
      setSelectedZoteroItemKey(null);
      setSourceViewSlides(null);
      setReaderTabs((previous) => {
        const nextTab = buildReaderTab(normalizedHash, options?.fallbackSource);
        if (!options?.preserveTabs) {
          return [nextTab];
        }
        if (previous.some((tab) => tab.pdf_hash === normalizedHash)) {
          return previous;
        }
        return [...previous, nextTab];
      });
      setSourceView({
        highlightId: options?.highlightId ?? null,
        sourceKey: options?.fallbackSource || normalizedHash,
        pdfHash: normalizedHash,
        outlineAnchorText: options?.outlineAnchorText?.trim() || undefined,
        outlineAnchorToken: Date.now()
      });
    },
    [buildReaderTab, forceSourceView]
  );

  const handleSelectSource = useCallback(
    (source: SourceListItem) => {
      if (!source.pdf_hash) {
        handleSelectAllSources();
        return;
      }
      activateReaderSource(source.pdf_hash, {
        preserveTabs: true,
        fallbackSource: source.source,
      });
    },
    [activateReaderSource, handleSelectAllSources]
  );

  const handleOpenSourceByHash = useCallback(
    (pdfHash: string, outlineAnchorText?: string) => {
      activateReaderSource(pdfHash, {
        outlineAnchorText,
        preserveTabs: true
      });
    },
    [activateReaderSource]
  );

  const handleActivateReaderTab = useCallback(
    (pdfHash: string) => {
      const matchedTab = readerTabs.find((tab) => tab.pdf_hash === pdfHash);
      activateReaderSource(pdfHash, {
        preserveTabs: true,
        fallbackSource: matchedTab?.source
      });
    },
    [activateReaderSource, readerTabs]
  );

  const handleCloseReaderTab = useCallback(
    (pdfHash: string) => {
      const normalizedHash = pdfHash.trim();
      if (!normalizedHash) return;
      const nextTabs = readerTabs.filter((tab) => tab.pdf_hash !== normalizedHash);
      if (!nextTabs.length) {
        handleCloseSourceView();
        return;
      }
      setReaderTabs(nextTabs);
      if (sourceView?.pdfHash === normalizedHash) {
        const fallbackTab = nextTabs[nextTabs.length - 1];
        if (fallbackTab?.pdf_hash) {
          setSourceView((current) =>
            current
              ? {
                  ...current,
                  highlightId: null,
                  sourceKey: fallbackTab.source,
                  pdfHash: fallbackTab.pdf_hash ?? undefined,
                  outlineAnchorText: undefined,
                  outlineAnchorToken: Date.now()
                }
              : current
          );
        }
      }
    },
    [handleCloseSourceView, readerTabs, sourceView?.pdfHash]
  );

  const handleReorderReaderTabs = useCallback(
    (orderedSourceHashes: string[]) => {
      const normalizedHashes = orderedSourceHashes.map((hash) => hash.trim()).filter(Boolean);
      if (!normalizedHashes.length) return;
      const currentByHash = new Map(
        readerTabs
          .map((tab) => {
            const pdfHash = (tab.pdf_hash || "").trim();
            return pdfHash ? [pdfHash, tab] as const : null;
          })
          .filter(Boolean) as Array<readonly [string, ReaderTab]>
      );
      setReaderTabs(
        normalizedHashes.map((hash) => currentByHash.get(hash) ?? buildReaderTab(hash))
      );
    },
    [buildReaderTab, readerTabs]
  );

  const handleOpenHighlightSource = useCallback(
    (highlight: Slide) => {
      const article = (highlight.article || "").trim();
      const pdfHash = (highlight.pdf_hash || "").trim();
      if (!article && !pdfHash) {
        return;
      }
      if (pdfHash) {
        activateReaderSource(pdfHash, {
          preserveTabs: true,
          highlightId: highlight.id,
          fallbackSource: article || pdfHash
        });
        return;
      }
      setSourceView({
        highlightId: highlight.id,
        sourceKey: article || "all",
        pdfHash: undefined,
      });
    },
    [activateReaderSource]
  );

  const testSourceView = useMemo<SourceViewState>(() => {
    if (!isTestRoute) return ALL_SOURCES_VIEW;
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

  const resolvedSourceView = useMemo<SourceViewState>(() => {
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

  const activeZoteroCollection = useMemo(() => {
    if (!resolvedSourceView?.sourceKey?.startsWith("zotero:")) return null;
    const collectionKey = resolvedSourceView.sourceKey.replace("zotero:", "");
    return findZoteroCollection(zotero.tree?.nodes ?? [], collectionKey);
  }, [resolvedSourceView?.sourceKey, zotero.tree?.nodes]);
  const zoteroSearchScopeOptions = useMemo(
    () => listZoteroCollections(zotero.tree?.nodes ?? []),
    [zotero.tree?.nodes]
  );
  const initialSearchScopeKeys = useMemo(
    () => (activeZoteroCollection ? [`folder:${activeZoteroCollection.key}`] : []),
    [activeZoteroCollection?.key]
  );

  const dynamicResolvedSourceView = resolvedSourceView;
  const activeOutlineScope = useMemo(() => {
    if (dynamicResolvedSourceView?.sourceKey?.startsWith("zotero:") && activeZoteroCollection) {
      return { type: "folder" as const, key: activeZoteroCollection.key };
    }
    if (dynamicResolvedSourceView?.pdfHash) {
      return { type: "document" as const, key: dynamicResolvedSourceView.pdfHash };
    }
    return null;
  }, [
    activeZoteroCollection,
    dynamicResolvedSourceView?.pdfHash,
    dynamicResolvedSourceView?.sourceKey,
  ]);

  const activeSourcePdfHashes = useMemo(() => {
    if (dynamicResolvedSourceView.pdfHash) {
      return [dynamicResolvedSourceView.pdfHash];
    }
    return [];
  }, [dynamicResolvedSourceView]);

  const activeSourcePdfHashesKey = useMemo(
    () => activeSourcePdfHashes.join("|"),
    [activeSourcePdfHashes]
  );

  const fetchSlidesForPdfHash = useCallback(async (pdfHash: string): Promise<Slide[]> => {
    const cached = sourceSlidesCacheRef.current.get(pdfHash);
    if (cached) {
      return cloneSlides(cached);
    }

    const data = await fetchHighlightsApi(pdfHash);
    const items = Array.isArray(data) ? data : [];
    const mapped = mapHighlightsToSlides(items.map((item) => normalizeHighlight(item)));
    sourceSlidesCacheRef.current.set(pdfHash, mapped);
    return cloneSlides(mapped);
  }, []);

  const loadActiveSourceSlides = useCallback(async (): Promise<Slide[] | null> => {
    if (!activeSourcePdfHashes.length) {
      return null;
    }

    const slideGroups = await Promise.all(activeSourcePdfHashes.map((pdfHash) => fetchSlidesForPdfHash(pdfHash)));
    const mergedSlides = slideGroups.flat();
    return applySpaceAssignmentsToSlides(mergedSlides, spaceAssignments);
  }, [activeSourcePdfHashes, fetchSlidesForPdfHash, spaceAssignments]);

  const refreshActiveSourceSlides = useCallback(async () => {
    if (!activeSourcePdfHashes.length) {
      setSourceViewSlides(null);
      return;
    }

    activeSourcePdfHashes.forEach((pdfHash) => {
      sourceSlidesCacheRef.current.delete(pdfHash);
    });
    const nextSlides = await loadActiveSourceSlides();
    startTransition(() => {
      setSourceViewSlides(nextSlides);
    });
  }, [activeSourcePdfHashes, loadActiveSourceSlides]);

  const activeSourceHash = dynamicResolvedSourceView.pdfHash ?? null;
  const isAllSourcesActive =
    dynamicResolvedSourceView.sourceKey === "all" && !dynamicResolvedSourceView.pdfHash;

  useEffect(() => {
    if (isTestRoute || forceSourceView) {
      setSourceViewSlides(null);
      return;
    }
    if (dynamicResolvedSourceView.sourceKey?.startsWith("zotero:")) {
      return;
    }
    if (!activeSourcePdfHashes.length) {
      setSourceViewSlides(null);
      return;
    }

    let cancelled = false;
    const load = async () => {
      try {
        const nextSlides = await loadActiveSourceSlides();
        if (cancelled) return;
        startTransition(() => {
          setSourceViewSlides(nextSlides);
        });
      } catch (err) {
        if (cancelled) return;
        console.warn("[App] Failed to load source highlights:", err);
        setSourceViewSlides(null);
      }
    };

    void load();
    return () => {
      cancelled = true;
    };
  }, [
    activeSourcePdfHashesKey,
    dynamicResolvedSourceView?.sourceKey,
    forceSourceView,
    isTestRoute,
    loadActiveSourceSlides,
  ]);

  useEffect(() => {
    if (didAutoOpenInitialSourceRef.current) return;
    if (isTestRoute || forceSourceView) return;
    if (sourceView.pdfHash || sourceView.sourceKey !== "all") return;
    const firstSource = sources.find((source) => source.pdf_hash);
    if (!firstSource?.pdf_hash) return;

    didAutoOpenInitialSourceRef.current = true;
    setReaderTabs([buildReaderTab(firstSource.pdf_hash, firstSource.source)]);
    setSourceView({
      highlightId: null,
      sourceKey: firstSource.source,
      pdfHash: firstSource.pdf_hash,
    });
  }, [buildReaderTab, forceSourceView, isTestRoute, sourceView, sources]);

  useEffect(() => {
    const activePdfHash = (sourceView.pdfHash || "").trim();
    if (!activePdfHash) return;

    setReaderTabs((previous) => {
      if (previous.some((tab) => (tab.pdf_hash || "").trim() === activePdfHash)) {
        return previous;
      }
      return [...previous, buildReaderTab(activePdfHash, sourceView.sourceKey)];
    });
  }, [buildReaderTab, sourceView.pdfHash, sourceView.sourceKey]);

  const loadZoteroCollectionSlides = useCallback(
    async (
      collection: ZoteroCollectionNode,
      options?: { forceRefresh?: boolean; silent?: boolean }
    ) => {
      const forceRefresh = options?.forceRefresh === true;
      const silent = options?.silent === true;
      const cachedSlides = !forceRefresh
        ? zoteroCollectionSlidesCacheRef.current.get(collection.key)
        : undefined;

      if (cachedSlides !== undefined) {
        return applySpaceAssignmentsToSlides(cloneSlides(cachedSlides), spaceAssignments);
      }

      const loadingToast = silent
        ? null
        : toast.loading(`Cargando highlights de "${collection.name}"...`);

      try {
        const result = await loadZoteroCollectionHighlights(collection.key);
        const rawHighlights = Array.isArray(result?.highlights) ? result.highlights : [];
        const normalizedHighlights = rawHighlights.map((item: Record<string, unknown>) => normalizeHighlight(item));
        const rawSlides = mapHighlightsToSlides(normalizedHighlights);
        seedZoteroCollectionCaches(collection, rawSlides);
        const nextSlides = applySpaceAssignmentsToSlides(cloneSlides(rawSlides), spaceAssignments);
        mergeSlidesIntoState(nextSlides);
        await zotero.reload();
        if (loadingToast) {
          toast.dismiss(loadingToast);
        }
        return nextSlides;
      } catch (err) {
        if (loadingToast) {
          toast.dismiss(loadingToast);
        }
        throw err;
      }
    },
    [mergeSlidesIntoState, seedZoteroCollectionCaches, spaceAssignments, zotero.reload]
  );

  const handleResolveZoteroSearchScope = useCallback(
    async (scopeKey: string): Promise<SearchScopeData> => {
      const normalizedScopeKey = scopeKey.startsWith("folder:")
        ? scopeKey.replace("folder:", "")
        : scopeKey;
      const collection = findZoteroCollection(zotero.tree?.nodes ?? [], normalizedScopeKey);
      if (!collection) {
        throw new Error("No se pudo encontrar la carpeta de Zotero.");
      }

      const nextSlides = await loadZoteroCollectionSlides(collection, { silent: true });
      const highlights = nextSlides.map((highlight) => ({
        id: highlight.id,
        highlighted_text: highlight.title || "",
        embedded_text: highlight.embedding_text || highlight.title || "",
        source: highlight.article || collection.name,
        pdf_hash: highlight.pdf_hash || undefined,
        color: highlight.sourceTerm || "",
        color_hex: highlight.color_hex,
        page: highlight.page ?? null,
      }));
      const pdfHashes = Array.from(
        new Set(
          nextSlides
            .map((highlight) => (highlight.pdf_hash || "").trim())
            .filter(Boolean)
        )
      );

      return {
        highlights,
        pdfHashes,
      };
    },
    [loadZoteroCollectionSlides, zotero.tree?.nodes]
  );

  const openZoteroCollection = useCallback(
    async (
      collection: ZoteroCollectionNode,
      options?: { forceRefresh?: boolean }
    ) => {
      const forceRefresh = options?.forceRefresh === true;
      const cachedSlides = !forceRefresh
        ? zoteroCollectionSlidesCacheRef.current.get(collection.key)
        : undefined;

      setSelectedZoteroCollectionKey(collection.key);
      setSelectedZoteroItemKey(null);
      setReaderTabs([]);
      setSourceView({
        highlightId: null,
        sourceKey: `zotero:${collection.key}`,
      });

      if (cachedSlides !== undefined) {
        const nextSlides = applySpaceAssignmentsToSlides(cloneSlides(cachedSlides), spaceAssignments);
        startTransition(() => {
          setSourceViewSlides(nextSlides);
        });
        return;
      }

      if (selectedZoteroCollectionKey !== collection.key) {
        setSourceViewSlides([]);
      }

      try {
        const nextSlides = await loadZoteroCollectionSlides(collection, { forceRefresh });
        startTransition(() => {
          setSourceViewSlides(nextSlides);
        });
      } catch (err) {
        toast.error(err instanceof Error ? err.message : "No se pudieron cargar los highlights de Zotero");
        startTransition(() => {
          setSourceViewSlides([]);
        });
      }
    },
    [loadZoteroCollectionSlides, selectedZoteroCollectionKey, spaceAssignments]
  );

  const handleSelectZoteroCollection = useCallback((collection: ZoteroCollectionNode) => {
    void openZoteroCollection(collection);
  }, [openZoteroCollection]);

  const handleSelectZoteroItem = useCallback(async (item: ZoteroItemNode) => {
    if (!item.has_pdf_attachment) {
      toast.error("Este item de Zotero no tiene un PDF compatible.");
      return;
    }

    const loadingToast = toast.loading(`Abriendo "${item.title}"...`);
    try {
      const materialized = await materializeZoteroItem(item.key);
      const pdfHash = materialized.pdf_hash.trim();
      const shouldRefreshSources = !item.pdf_hash || item.pdf_hash !== pdfHash;
      await Promise.all([
        zotero.reload(),
        shouldRefreshSources ? fetchSources() : Promise.resolve(),
      ]);

      if (!pdfHash) {
        throw new Error("No se pudo materializar el PDF de Zotero.");
      }

      sourceSlidesCacheRef.current.delete(pdfHash);
      const itemSlides = await fetchSlidesForPdfHash(pdfHash);
      const nextSlides = applySpaceAssignmentsToSlides(itemSlides, spaceAssignments);
      mergeSlidesIntoState(nextSlides);
      activateReaderSource(pdfHash, {
        preserveTabs: true,
        highlightId: nextSlides[0]?.id ?? null,
        fallbackSource: item.title,
      });
      setSelectedZoteroCollectionKey(null);
      setSelectedZoteroItemKey(item.key);
      startTransition(() => {
        setSourceViewSlides(nextSlides);
      });
      toast.dismiss(loadingToast);
    } catch (err) {
      toast.dismiss(loadingToast);
      toast.error(err instanceof Error ? err.message : "No se pudo abrir el PDF de Zotero");
    }
  }, [activateReaderSource, fetchSlidesForPdfHash, fetchSources, mergeSlidesIntoState, spaceAssignments, zotero.reload]);

  const handleRefreshHighlights = useCallback(() => {
    if (dynamicResolvedSourceView?.sourceKey?.startsWith("zotero:") && activeZoteroCollection) {
      void openZoteroCollection(activeZoteroCollection, { forceRefresh: true });
      return;
    }
    if (activeSourcePdfHashes.length) {
      void Promise.all([refreshActiveSourceSlides(), fetchSources()]);
      return;
    }
    void Promise.all([fetchHighlights(), fetchSources()]);
  }, [activeSourcePdfHashes.length, activeZoteroCollection, dynamicResolvedSourceView?.sourceKey, fetchHighlights, fetchSources, openZoteroCollection, refreshActiveSourceSlides]);

  const handleCreateSpace = useCallback(async (name?: string) => {
    const spaceName = name?.trim() || undefined;
    try {
      // Call backend to create space and get the proper ID
      const res = await fetch(apiUrl("/api/spaces"), {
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
    setReaderTabs([]);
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
      updateSlideCollections((prev) => {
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
    [updateSlideCollections]
  );

  const handleLocalAssignHighlights = useCallback(
    (clusterId: string, highlightIds: string[]) => {
      const cluster = localClusters.find((item) => item.id === clusterId);
      const clusterName = cluster?.name ?? "Cluster";
      const clusterColor = cluster?.color ?? "#D1D1D1";
      updateSlideCollections((prev) => {
        const idSet = new Set(highlightIds);
        return prev.map((slide) =>
          idSet.has(slide.id)
            ? { ...slide, clusterId, clusterName, clusterColor }
            : slide
        );
      });
    },
    [localClusters, updateSlideCollections]
  );

  const handleLocalRemoveHighlights = useCallback((_clusterId: string, highlightIds: string[]) => {
    updateSlideCollections((prev) =>
      prev.map((slide) =>
        highlightIds.includes(slide.id)
          ? { ...slide, clusterId: undefined, clusterName: undefined, clusterColor: undefined }
          : slide
      )
    );
  }, [updateSlideCollections]);

  const handleMoveToSpace = useCallback((spaceId: string, highlightIds: string[]) => {
    // Update slides to include this space in their spaceIds
    // (counts are computed automatically in spacesWithCounts)
    updateSlideCollections((prev) =>
      prev.map((slide) => {
        if (!highlightIds.includes(slide.id)) return slide;
        const currentSpaceIds = slide.spaceIds || [];
        if (currentSpaceIds.includes(spaceId)) return slide;
        return { ...slide, spaceIds: [...currentSpaceIds, spaceId] };
      })
    );
  }, [updateSlideCollections]);

  const handleCreateHighlight = useCallback(
    async (data: any) => {
      try {
        const createdHighlight = await createHighlight(data);
        if (activeSourcePdfHashes.length) {
          const nextSlide = mapHighlightToSlide(normalizeHighlight(createdHighlight), slides.length);
          const nextSpaceIds = Array.isArray(data?.spaceIds)
            ? data.spaceIds.filter(Boolean)
            : data?.spaceId
              ? [data.spaceId]
              : undefined;
          updateSlideCollections((previous) => {
            if (previous.some((slide) => slide.id === nextSlide.id)) {
              return previous;
            }
            return [...previous, { ...nextSlide, spaceIds: nextSpaceIds }];
          });
        }
        toast.success("Highlight creado");
        if (activeSourcePdfHashes.length) {
          await Promise.all([refreshActiveSourceSlides(), fetchSources()]);
          return;
        }
        await Promise.all([fetchHighlights(), fetchSources()]);
      } catch (err) {
        toast.error("No se pudo crear el highlight");
      }
    },
    [activeSourcePdfHashes.length, fetchHighlights, fetchSources, refreshActiveSourceSlides, slides.length, updateSlideCollections]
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
          sourceSlidesCacheRef.current.clear();
          updateSlideCollections((previous) => previous.filter((slide) => slide.id !== id));
          await fetchSources();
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
    [DELETE_TOAST_DURATION_MS, fetchSources, updateSlideCollections]
  );

  // ========== Computed Values ==========
  const isPdfProcessing = uploadStatus === "loading";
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
      updateSlideCollections((prev) =>
        prev.map((slide) =>
          slide.id === id
            ? { ...slide, sourceTerm: colorName, color_hex: colorHex, colorHex }
            : slide
        )
      );
      try {
        await updateHighlightColor(id, colorName);
        sourceSlidesCacheRef.current.clear();
      } catch (err) {
        toast.error("No se pudo actualizar el color");
        if (activeSourcePdfHashes.length) {
          await refreshActiveSourceSlides();
          return;
        }
        await fetchHighlights();
      }
    },
    [activeSourcePdfHashes.length, fetchHighlights, refreshActiveSourceSlides, resolveColorNameFromHex, updateSlideCollections]
  );

  const sourceHighlights = useMemo(() => {
    if (dynamicResolvedSourceView.sourceKey?.startsWith("zotero:")) {
      return sourceViewSlides ?? [];
    }
    const hasPdfScopedSource = activeSourcePdfHashes.length > 0;
    const sourceItems = isTestRoute
      ? (slides.length ? slides : demoSlides)
      : (forceSourceView ? demoSlides : hasPdfScopedSource && sourceViewSlides !== null ? sourceViewSlides : slides);
    let filtered = sourceItems;

    // Filter highlights for source view
    if (dynamicResolvedSourceView.pdfHash) {
      filtered = filtered.filter((h) => h.pdf_hash === dynamicResolvedSourceView.pdfHash);
    } else if (dynamicResolvedSourceView.sourceKey?.startsWith("space:")) {
      const spaceId = dynamicResolvedSourceView.sourceKey.replace("space:", "");
      filtered = filtered.filter((h) => h.spaceIds?.includes(spaceId));
    } else if (dynamicResolvedSourceView.sourceKey === "all") {
      filtered = filtered;
    } else if (dynamicResolvedSourceView.sourceKey) {
      filtered = filtered.filter((h) => h.article === dynamicResolvedSourceView.sourceKey);
    } else if (dynamicResolvedSourceView.highlightId) {
      filtered = filtered.filter((h) => h.id === dynamicResolvedSourceView.highlightId);
    }

    if (pendingDeleteIds.length) {
      const pendingSet = new Set(pendingDeleteIds);
      filtered = filtered.filter((h) => !pendingSet.has(h.id));
    }
    return filtered;
  }, [activeSourcePdfHashes.length, demoSlides, dynamicResolvedSourceView, forceSourceView, isTestRoute, pendingDeleteIds, slides, sourceViewSlides]);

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
  const isSpaceView = dynamicResolvedSourceView.sourceKey?.startsWith("space:");
  const isZoteroCollectionView = dynamicResolvedSourceView.sourceKey?.startsWith("zotero:");
  const activeSpace = useMemo(() => {
    if (!isSpaceView || !dynamicResolvedSourceView.sourceKey) return null;
    const spaceId = dynamicResolvedSourceView.sourceKey.replace("space:", "");
    return spacesWithCounts.find(s => s.id === spaceId) ?? null;
  }, [dynamicResolvedSourceView.sourceKey, isSpaceView, spacesWithCounts]);

  // ========== Render ==========
  return (
    <SidebarProvider defaultOpen>
      <Sidebar collapsible="icon">
        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupLabel>Artículos</SidebarGroupLabel>
            <SidebarGroupContent>
              <ZoteroConnectionCard
                status={zotero.status}
                loading={zotero.loading}
                error={zotero.error}
                onRefresh={zotero.refresh}
              />
              <div className="mt-2">
                <ZoteroSidebarTree
                  nodes={zotero.tree?.nodes ?? []}
                  loading={zotero.loading}
                  selectedCollectionKey={selectedZoteroCollectionKey}
                  selectedItemKey={selectedZoteroItemKey}
                  onSelectCollection={handleSelectZoteroCollection}
                  onSelectItem={handleSelectZoteroItem}
                />
              </div>
            </SidebarGroupContent>
          </SidebarGroup>
          <SidebarSeparator />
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
        <SourceContentView
          apiBase={API_BASE}
          highlights={sourceHighlights}
          activeHighlightId={dynamicResolvedSourceView.highlightId}
          sourcePdfHash={dynamicResolvedSourceView.pdfHash}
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
          headerTitle={activeSpace?.name || activeZoteroCollection?.name || undefined}
          hideSourcePanel={Boolean(isSpaceView || isZoteroCollectionView)}
          onRemoveHighlightFromCluster={handleLocalRemoveHighlights}
          onRefreshClusters={undefined}
          onRefreshHighlights={handleRefreshHighlights}
          onNavigateToSpace={handleSelectSpace}
          onOpenHighlightSource={handleOpenHighlightSource}
          onOpenSourceByHash={handleOpenSourceByHash}
          readerTabs={readerTabs}
          activeReaderHash={dynamicResolvedSourceView.pdfHash ?? null}
          availableSources={sources}
          onActivateReaderTab={handleActivateReaderTab}
          onCloseReaderTab={handleCloseReaderTab}
          onOpenAdditionalSource={handleOpenSourceByHash}
          onReorderReaderTabs={handleReorderReaderTabs}
          searchScopeOptions={activeZoteroCollection ? zoteroSearchScopeOptions : []}
          searchInitialScopeKeys={initialSearchScopeKeys}
          onResolveSearchScope={handleResolveZoteroSearchScope}
          outlineScope={activeOutlineScope ?? undefined}
          outlineAnchorText={dynamicResolvedSourceView.outlineAnchorText}
          outlineAnchorToken={dynamicResolvedSourceView.outlineAnchorToken}
        />
      </SidebarInset>
    </SidebarProvider>
  );
}

export default AppRefactored;
