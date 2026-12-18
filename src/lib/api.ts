/**
 * API Client - Centralized API calls
 */

import type { ZoteroStatusResponse, ZoteroSyncResponse, ZoteroTreeResponse } from "../types";

/**
 * In production we typically serve the frontend and backend from the same origin
 * (or via a reverse proxy). Defaulting to localhost breaks deployed builds and
 * surfaces as "Failed to fetch" in the browser.
 */
const RAW_API_BASE = (import.meta.env.VITE_API_BASE ?? "").toString().trim();

const shouldIgnoreConfiguredBase = (base: string) => {
  if (!base) return false;
  if (typeof window === "undefined") return false;

  // If the app is running on a non-localhost origin, a localhost API base is almost certainly misconfigured
  // and will cause net::ERR_CONNECTION_TIMED_OUT.
  const isAppLocalhost =
    window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";

  const isBaseLocalhost = /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(base);
  return !isAppLocalhost && isBaseLocalhost;
};

const API_BASE = shouldIgnoreConfiguredBase(RAW_API_BASE) ? "" : RAW_API_BASE;
const apiUrl = (path: string) => (API_BASE ? `${API_BASE}${path}` : path);
const apiUrlWithBase = (path: string, apiBase?: string) => {
  const normalizedBase = (apiBase ?? "").trim().replace(/\/$/, "");
  return normalizedBase ? `${normalizedBase}${path}` : apiUrl(path);
};

// ========== Error Handling ==========

export const parseApiError = (data: any, fallback: string) => {
  const messageCandidate =
    data?.error?.message ??
    data?.detail?.error?.message ??
    data?.detail?.message ??
    data?.detail;
  const message = typeof messageCandidate === "string" ? messageCandidate : fallback;
  const code = data?.error?.code ?? data?.detail?.error?.code ?? data?.detail?.code ?? null;
  return { message, code };
};

export type SourceListResponse = {
  sources: Array<{
    pdf_hash?: string | null;
    source: string;
    highlight_count: number;
    title?: string | null;
    year?: number | null;
    metadata_status?: string | null;
  }>;
};

export type SourceMetadataCreator = {
  family?: string | null;
  given?: string | null;
  literal?: string | null;
};

export type SourceMetadataRecord = {
  pdf_hash: string;
  source?: string | null;
  title?: string | null;
  creators?: SourceMetadataCreator[] | null;
  year?: number | null;
};

export type SourceMetadataResponse = {
  source_hash: string;
  source?: string | null;
  status: string;
  metadata?: SourceMetadataRecord | null;
};

export type DocumentOutlineNode = {
  label: string;
  level: number;
  page_number: number;
  document_pdf_hash: string;
  source_label?: string | null;
  confidence: string | number;
  approximate: boolean;
};

export type DocumentOutlineResponse = {
  scope_type: "document" | "folder";
  scope_key: string;
  scope_label: string;
  approximate: boolean;
  source_document_count?: number | null;
  items: DocumentOutlineNode[];
};

export type ZoteroItemMetadataResponse = {
  item_key: string;
  attachment_key?: string | null;
  metadata?: {
    title?: string | null;
    creators?: SourceMetadataCreator[] | null;
    year?: number | null;
    publication_title?: string | null;
    doi?: string | null;
    isbn?: string | null;
    pmid?: string | null;
    url?: string | null;
  } | null;
};

export type ZoteroMaterializeResponse = {
  item_key: string;
  attachment_key: string;
  pdf_hash: string;
  highlight_count: number;
  source?: string | null;
};

export type ZoteroCollectionHighlightsResponse = {
  collection_key: string;
  item_count: number;
  items_loaded: number;
  highlight_count: number;
  highlights: Record<string, unknown>[];
};

export type SearchScopeOption = {
  key: string;
  type: "folder" | "file";
  label: string;
  item_count?: number | null;
  highlight_count?: number | null;
  pdf_hash?: string | null;
};

export type SearchScopeListResponse = {
  scopes: SearchScopeOption[];
  total: number;
};

const outlineCache = new Map<string, DocumentOutlineResponse>();
const outlineRequests = new Map<string, Promise<DocumentOutlineResponse>>();

const outlineCacheKey = (scopeType: "document" | "folder", scopeKey: string) =>
  `${scopeType}:${scopeKey.trim()}`;

const readCachedOutline = (scopeType: "document" | "folder", scopeKey: string) => {
  const cached = outlineCache.get(outlineCacheKey(scopeType, scopeKey));
  return cached ?? null;
};

const fetchCachedOutline = async (
  scopeType: "document" | "folder",
  scopeKey: string,
  request: () => Promise<Response>,
  signal?: AbortSignal
): Promise<DocumentOutlineResponse> => {
  const normalizedKey = outlineCacheKey(scopeType, scopeKey);
  const cached = outlineCache.get(normalizedKey);
  if (cached) {
    return cached;
  }

  const pending = outlineRequests.get(normalizedKey);
  if (pending) {
    return pending;
  }

  const pendingRequest = request()
    .then(async (response) => {
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      const payload = (await response.json()) as DocumentOutlineResponse;
      outlineCache.set(normalizedKey, payload);
      outlineRequests.delete(normalizedKey);
      return payload;
    })
    .catch((error) => {
      outlineRequests.delete(normalizedKey);
      throw error;
    });

  outlineRequests.set(normalizedKey, pendingRequest);
  if (signal) {
    signal.addEventListener(
      "abort",
      () => {
        outlineRequests.delete(normalizedKey);
      },
      { once: true }
    );
  }
  return pendingRequest;
};

export const fetchSourceList = async (): Promise<SourceListResponse> => {
  const response = await fetch(apiUrl("/api/source/list"));
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const fetchSearchScopes = async (params?: {
  query?: string;
  types?: Array<"folder" | "file">;
  limit?: number;
  apiBase?: string;
  signal?: AbortSignal;
}): Promise<SearchScopeListResponse> => {
  const searchParams = new URLSearchParams();
  if (params?.query) searchParams.set("q", params.query);
  if (params?.types?.length) searchParams.set("types", params.types.join(","));
  if (params?.limit) searchParams.set("limit", params.limit.toString());

  const suffix = searchParams.toString();
  const response = await fetch(
    apiUrlWithBase(`/api/search/scopes${suffix ? `?${suffix}` : ""}`, params?.apiBase),
    params?.signal ? { signal: params.signal } : undefined
  );
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

// ========== Zotero API ==========

export const fetchZoteroStatus = async (signal?: AbortSignal): Promise<ZoteroStatusResponse> => {
  const response = await fetch(apiUrl("/api/zotero/status"), { signal });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error fetching Zotero status");
    throw new Error(message);
  }
  return response.json();
};

export const syncZoteroLibrary = async (): Promise<ZoteroSyncResponse> => {
  const response = await fetch(apiUrl("/api/zotero/sync"), {
    method: "POST"
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error syncing Zotero library");
    throw new Error(message);
  }
  return response.json();
};

export const fetchZoteroTree = async (signal?: AbortSignal): Promise<ZoteroTreeResponse> => {
  const response = await fetch(apiUrl("/api/zotero/tree"), { signal });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error fetching Zotero tree");
    throw new Error(message);
  }
  return response.json();
};

export const refreshZoteroCollectionsTree = async (signal?: AbortSignal): Promise<ZoteroTreeResponse> => {
  const response = await fetch(apiUrl("/api/zotero/collections/refresh"), {
    method: "POST",
    signal,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error refreshing Zotero collections");
    throw new Error(message);
  }
  return response.json();
};

export const reloadZoteroState = async (signal?: AbortSignal) => {
  const [status, tree] = await Promise.all([
    fetchZoteroStatus(signal),
    fetchZoteroTree(signal),
  ]);
  return { status, tree };
};

export const loadZoteroCollectionHighlights = async (
  collectionKey: string
): Promise<ZoteroCollectionHighlightsResponse> => {
  const response = await fetch(apiUrl(`/api/zotero/collections/${encodeURIComponent(collectionKey)}/highlights`), {
    method: "POST"
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error loading Zotero collection highlights");
    throw new Error(message);
  }
  return response.json();
};

export const materializeZoteroItem = async (itemKey: string): Promise<ZoteroMaterializeResponse> => {
  const response = await fetch(apiUrl(`/api/zotero/items/${encodeURIComponent(itemKey)}/materialize`), {
    method: "POST"
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error materializing Zotero item");
    throw new Error(message);
  }
  return response.json();
};

export const fetchZoteroItemMetadata = async (
  itemKey: string,
  signal?: AbortSignal
): Promise<ZoteroItemMetadataResponse> => {
  const response = await fetch(
    apiUrl(`/api/zotero/items/${encodeURIComponent(itemKey)}/metadata`),
    signal ? { signal } : undefined
  );
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

// ========== Highlights API ==========

export const fetchHighlights = async (pdfHash?: string) => {
  const url = pdfHash
    ? apiUrl(`/api/highlights?pdf_hash=${encodeURIComponent(pdfHash)}`)
    : apiUrl("/api/highlights?allow_cached=true");
  
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const createHighlight = async (payload: {
  highlightedText: string;
  embeddedText: string;
  line: number;
  source: string;
  color: string;
  pdfHash?: string;
  page?: number;
  spaceId?: string;
  spaceIds?: string[];
}) => {
  const response = await fetch(apiUrl("/api/highlights"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      highlighted_text: payload.highlightedText,
      embedded_text: payload.embeddedText,
      line: payload.line,
      source: payload.source,
      color: payload.color,
      pdf_hash: payload.pdfHash,
      page: payload.page,
      space_id: payload.spaceId,
      space_ids: payload.spaceIds
    })
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const updateHighlightColor = async (highlightId: string, color: string) => {
  const response = await fetch(apiUrl(`/api/highlights/${highlightId}/color`), {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ color })
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const deleteHighlight = async (highlightId: string) => {
  const response = await fetch(apiUrl(`/api/highlights/${highlightId}`), {
    method: "DELETE"
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const searchHighlights = async (params: {
  query?: string;
  sources?: string;
  colors?: string;
  pages?: string;
  fuzzyThreshold?: number;
  scopeKeys?: string[];
  apiBase?: string;
  signal?: AbortSignal;
}) => {
  const searchParams = new URLSearchParams();
  if (params.query) searchParams.set("q", params.query);
  if (params.sources) searchParams.set("sources", params.sources);
  if (params.colors) searchParams.set("colors", params.colors);
  if (params.pages) searchParams.set("pages", params.pages);
  if (params.fuzzyThreshold) searchParams.set("fuzzy_threshold", params.fuzzyThreshold.toString());
  if (params.scopeKeys?.length) searchParams.set("scope_keys", params.scopeKeys.join(","));

  const response = await fetch(
    apiUrlWithBase(`/api/highlights/search?${searchParams}`, params.apiBase),
    params.signal ? { signal: params.signal } : undefined
  );
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

// ========== Unified Search API (PRD-0001) ==========

export type UnifiedSearchResult = {
  id: string;
  text: string;
  source_type: "highlight" | "block";
  is_highlighted: boolean;
  page: number;
  source: string;
  similarity_score: number;
  color?: string | null;
  color_hex?: string | null;
  pdf_hash: string;
};

export type UnifiedSearchResponse = {
  results: {
    highlights: UnifiedSearchResult[];
    blocks: UnifiedSearchResult[];
  };
  highlights_count: number;
  blocks_count: number;
  total: number;
  query_time_ms: number;
  filters_applied: Record<string, unknown>;
};

export const searchAll = async (params: {
  query: string;
  limit?: number;
  threshold?: number;
  pdfHashes?: string[];
  scopeKeys?: string[];
  contentOnly?: boolean;
  apiBase?: string;
  signal?: AbortSignal;
}): Promise<UnifiedSearchResponse> => {
  const searchParams = new URLSearchParams();
  searchParams.set("q", params.query);
  if (params.limit) searchParams.set("limit", params.limit.toString());
  if (params.threshold) searchParams.set("threshold", params.threshold.toString());
  if (params.pdfHashes?.length) searchParams.set("pdf_hashes", params.pdfHashes.join(","));
  if (params.scopeKeys?.length) searchParams.set("scope_keys", params.scopeKeys.join(","));
  if (params.contentOnly) searchParams.set("content_only", "true");

  const response = await fetch(
    apiUrlWithBase(`/api/search?${searchParams}`, params.apiBase),
    params.signal ? { signal: params.signal } : undefined
  );
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export type SemanticSearchExcerpt = {
  excerpt_text: string;
  excerpt_score: number;
  start_char: number;
  end_char: number;
  parent_chunk_id: string;
};

export type SemanticSearchResult = {
  result_id: string;
  score: number;
  excerpts: SemanticSearchExcerpt[];
  chunk_text?: string | null;
  source_title: string;
  location: {
    page?: number | null;
    section?: string | null;
    position?: Record<string, unknown>;
  };
  metadata: Record<string, unknown>;
  debug?: Record<string, unknown> | null;
  confidence_warning?: string | null;
};

export type SemanticSearchResponse = {
  results: SemanticSearchResult[];
  total: number;
  index_version: string;
  corpus_version: string;
  query_time_ms: number;
};

export type SemanticFolderIndexStatus = {
  scope_key: string;
  label: string;
  status: "idle" | "queued" | "running" | "ready" | "failed";
  ready: boolean;
  chunk_count: number;
  window_count: number;
  source_count: number;
  index_version?: string | null;
  corpus_version?: string | null;
  last_build_at?: string | null;
  error?: Record<string, unknown> | null;
};

export type SemanticSearchJobStatus = {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed";
  job_type: "prefetch" | "on_demand";
  phase?: string | null;
  force_rebuild: boolean;
  requested_source_count: number;
  processed_sources: number;
  total_sources: number;
  completed_batches: number;
  total_batches: number;
  progress: number;
  source_ids: string[];
  scope_keys: string[];
  completed_scopes: string[];
  pending_scopes: string[];
  current_scope_key?: string | null;
  device?: string | null;
  accepted_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  error?: Record<string, unknown> | null;
  result?: Record<string, unknown> | null;
};

export type SemanticIndexStatusResponse = {
  ready: boolean;
  active_index_version?: string | null;
  corpus_version?: string | null;
  chunking_version?: string | null;
  windowing_version?: string | null;
  embedding_model_version?: string | null;
  chunk_count: number;
  window_count: number;
  source_count: number;
  pending_sources: number;
  last_build_at?: string | null;
  compute_device?: string | null;
  ingest_job?: SemanticSearchJobStatus | null;
  folders: SemanticFolderIndexStatus[];
};

export type SemanticSearchIngestResponse = {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed";
  job_type: "prefetch" | "on_demand";
  requested_source_count: number;
  scope_keys: string[];
  source_ids: string[];
  force_rebuild: boolean;
  active_index_version?: string | null;
  accepted_at: string;
};

export type SemanticSourceJobStatus = {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed" | "partial";
  job_type: "prefetch" | "on_demand";
  phase?: string | null;
  requested_source_count: number;
  processed_sources: number;
  progress: number;
  source_hashes: string[];
  scope_keys: string[];
  pending_source_hashes: string[];
  completed_source_hashes: string[];
  current_source_hash?: string | null;
  accepted_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  error?: Record<string, unknown> | null;
  result?: Record<string, unknown> | null;
};

export type SemanticSourceSummaryStatus = {
  source_hash: string;
  source_id: string;
  source_title: string;
  ready: boolean;
  summary_updated_at?: string | null;
  has_toc: boolean;
  has_abstract: boolean;
  has_conclusions: boolean;
  figure_count: number;
};

export type SemanticSourceSummaryStatusResponse = {
  summary_version: string;
  embedding_model_version?: string | null;
  source_count: number;
  ready_source_count: number;
  pending_source_count: number;
  last_build_at?: string | null;
  ingest_job?: SemanticSourceJobStatus | null;
  sources: SemanticSourceSummaryStatus[];
};

export type SemanticSourceExpansionStatus = {
  source_hash: string;
  source_id: string;
  source_title: string;
  ready: boolean;
  chunk_count: number;
  window_count: number;
  last_build_at?: string | null;
};

export type SemanticSourceExpansionStatusResponse = {
  expansion_version: string;
  source_count: number;
  ready_source_count: number;
  pending_source_count: number;
  expand_job?: SemanticSourceJobStatus | null;
  sources: SemanticSourceExpansionStatus[];
};

export type SemanticSourceSummaryIngestResponse = {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed";
  job_type: "prefetch" | "on_demand";
  requested_source_count: number;
  source_hashes: string[];
  scope_keys: string[];
  accepted_at: string;
};

export type SemanticSummarySearchHit = {
  source_hash: string;
  source_id: string;
  source_title: string;
  score: number;
  dense_score: number;
  summary_preview: string;
  coverage: Record<string, unknown>;
  summary: Record<string, unknown>;
};

export type SemanticSearchV2Response = {
  phase: "summary_ingest" | "source_expansion" | "completed" | "no_matches";
  status: "queued" | "running" | "completed" | "failed" | "partial" | "no_matches";
  current_stage:
    | "summary_ingest"
    | "source_expansion"
    | "excerpt_collection"
    | "completed"
    | "no_matches";
  query: string;
  matched_sources: SemanticSummarySearchHit[];
  matched_source_count: number;
  results: SemanticSearchResult[];
  total: number;
  excerpt_count: number;
  sources_started: number;
  sources_completed: number;
  current_source_hash?: string | null;
  current_source_title?: string | null;
  is_partial: boolean;
  summary_job?: SemanticSourceSummaryIngestResponse | null;
  expansion_job?: SemanticSourceJobStatus | null;
  summary_status?: SemanticSourceSummaryStatusResponse | null;
  expansion_status?: SemanticSourceExpansionStatusResponse | null;
  query_time_ms: number;
};

export const searchSemantic = async (params: {
  query: string;
  topK?: number;
  scopeKeys?: string[];
  includeFullChunk?: boolean;
  excerptCount?: number;
  excerptMaxChars?: number;
  debugSignals?: boolean;
  apiBase?: string;
  signal?: AbortSignal;
}): Promise<SemanticSearchResponse> => {
  const response = await fetch(apiUrlWithBase("/api/semantic-search/search", params.apiBase), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      query: params.query,
      top_k: params.topK ?? 10,
      scope_keys: params.scopeKeys,
      include_full_chunk: Boolean(params.includeFullChunk),
      excerpt_count: params.excerptCount ?? 3,
      excerpt_max_chars: params.excerptMaxChars ?? 500,
      debug_signals: Boolean(params.debugSignals),
    }),
    signal: params.signal,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error running semantic search");
    throw new Error(message);
  }
  return response.json();
};

export const ingestSemanticSearch = async (params?: {
  scopeKeys?: string[];
  sourceIds?: string[];
  forceRebuild?: boolean;
  apiBase?: string;
  signal?: AbortSignal;
}): Promise<SemanticSearchIngestResponse> => {
  const response = await fetch(apiUrlWithBase("/api/semantic-search/ingest", params?.apiBase), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      scope_keys: params?.scopeKeys,
      source_ids: params?.sourceIds,
      force_rebuild: Boolean(params?.forceRebuild),
    }),
    signal: params?.signal,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error enqueueing semantic ingest");
    throw new Error(message);
  }
  return response.json();
};

export const fetchSemanticIndexStatus = async (params?: {
  apiBase?: string;
  signal?: AbortSignal;
}): Promise<SemanticIndexStatusResponse> => {
  const response = await fetch(
    apiUrlWithBase("/api/semantic-search/index/status", params?.apiBase),
    params?.signal ? { signal: params.signal } : undefined
  );
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error fetching semantic index status");
    throw new Error(message);
  }
  return response.json();
};

export const fetchSemanticJobStatus = async (
  jobId: string,
  params?: { apiBase?: string; signal?: AbortSignal }
): Promise<SemanticSearchJobStatus> => {
  const response = await fetch(
    apiUrlWithBase(`/api/semantic-search/jobs/${encodeURIComponent(jobId)}`, params?.apiBase),
    params?.signal ? { signal: params.signal } : undefined
  );
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error fetching semantic job status");
    throw new Error(message);
  }
  return response.json();
};

export const ingestSemanticSourceSummaries = async (params?: {
  scopeKeys?: string[];
  sourceIds?: string[];
  forceRebuild?: boolean;
  apiBase?: string;
  signal?: AbortSignal;
}): Promise<SemanticSourceSummaryIngestResponse> => {
  const response = await fetch(apiUrlWithBase("/api/semantic-search/summaries/ingest", params?.apiBase), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      scope_keys: params?.scopeKeys,
      source_ids: params?.sourceIds,
      force_rebuild: Boolean(params?.forceRebuild),
    }),
    signal: params?.signal,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error enqueueing semantic source summaries ingest");
    throw new Error(message);
  }
  return response.json();
};

export const fetchSemanticSourceSummariesStatus = async (params?: {
  scopeKeys?: string[];
  sourceIds?: string[];
  apiBase?: string;
  signal?: AbortSignal;
}): Promise<SemanticSourceSummaryStatusResponse> => {
  const searchParams = new URLSearchParams();
  params?.scopeKeys?.forEach((scopeKey) => searchParams.append("scope_keys", scopeKey));
  params?.sourceIds?.forEach((sourceId) => searchParams.append("source_ids", sourceId));
  const queryString = searchParams.toString();
  const response = await fetch(
    apiUrlWithBase(
      `/api/semantic-search/summaries/status${queryString ? `?${queryString}` : ""}`,
      params?.apiBase
    ),
    params?.signal ? { signal: params.signal } : undefined
  );
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error fetching semantic source summaries status");
    throw new Error(message);
  }
  return response.json();
};

export const fetchSemanticExpandedSourcesStatus = async (params?: {
  scopeKeys?: string[];
  sourceIds?: string[];
  apiBase?: string;
  signal?: AbortSignal;
}): Promise<SemanticSourceExpansionStatusResponse> => {
  const searchParams = new URLSearchParams();
  params?.scopeKeys?.forEach((scopeKey) => searchParams.append("scope_keys", scopeKey));
  params?.sourceIds?.forEach((sourceId) => searchParams.append("source_ids", sourceId));
  const queryString = searchParams.toString();
  const response = await fetch(
    apiUrlWithBase(
      `/api/semantic-search/expanded-sources/status${queryString ? `?${queryString}` : ""}`,
      params?.apiBase
    ),
    params?.signal ? { signal: params.signal } : undefined
  );
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error fetching semantic expanded sources status");
    throw new Error(message);
  }
  return response.json();
};

export const searchSemanticV2 = async (params: {
  query: string;
  scopeKeys?: string[];
  sourceIds?: string[];
  sourceTopK?: number;
  topK?: number;
  excerptCount?: number;
  excerptMaxChars?: number;
  apiBase?: string;
  signal?: AbortSignal;
}): Promise<SemanticSearchV2Response> => {
  const response = await fetch(apiUrlWithBase("/api/semantic-search/v2/search", params.apiBase), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      query: params.query,
      scope_keys: params.scopeKeys,
      source_ids: params.sourceIds,
      source_top_k: params.sourceTopK ?? 5,
      top_k: params.topK ?? 10,
      excerpt_count: params.excerptCount ?? 2,
      excerpt_max_chars: params.excerptMaxChars ?? 500,
    }),
    signal: params.signal,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error running semantic search v2");
    throw new Error(message);
  }
  return response.json();
};

// ========== PDF Processing API ==========

export const uploadPdfs = async (files: File[], onProgress?: (loaded: number, total: number) => void) => {
  const formData = new FormData();
  files.forEach((file) => formData.append("files", file));

  return new Promise<any>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    
    if (onProgress) {
      xhr.upload.addEventListener("progress", (e) => {
        if (e.lengthComputable) {
          onProgress(e.loaded, e.total);
        }
      });
    }

    xhr.addEventListener("load", () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText));
        } catch {
          resolve(xhr.responseText);
        }
      } else {
        reject(new Error(`HTTP ${xhr.status}`));
      }
    });

    xhr.addEventListener("error", () => reject(new Error("Network error")));
    xhr.addEventListener("abort", () => reject(new Error("Upload aborted")));

    xhr.open("POST", apiUrl("/api/process-pdfs"));
    xhr.send(formData);
  });
};

// ========== Clusters API ==========

export const fetchClusters = async () => {
  const response = await fetch(apiUrl("/api/clusters"));
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const createCluster = async (name?: string) => {
  const response = await fetch(apiUrl("/api/clusters"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name })
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const updateCluster = async (clusterId: string, data: { name?: string; color?: string; description?: string }) => {
  const response = await fetch(apiUrl(`/api/clusters/${clusterId}`), {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data)
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

// ========== Source Content API ==========

export const fetchSourceContent = async (pdfHash: string, page: number) => {
  const response = await fetch(
    apiUrl(`/api/source-content?pdf_hash=${encodeURIComponent(pdfHash)}&page=${page}`)
  );
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const fetchSourceFullContent = async (sourceHash: string, signal?: AbortSignal) => {
  const response = await fetch(
    apiUrl(`/api/source/${encodeURIComponent(sourceHash)}`),
    signal ? { signal } : undefined
  );
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const fetchSourceMetadata = async (
  sourceHash: string,
  signal?: AbortSignal
): Promise<SourceMetadataResponse> => {
  const response = await fetch(
    apiUrl(`/api/source/${encodeURIComponent(sourceHash)}/metadata`),
    signal ? { signal } : undefined
  );
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const getCachedDocumentOutline = (sourceHash: string) =>
  readCachedOutline("document", sourceHash);

export const getCachedFolderOutline = (collectionKey: string) =>
  readCachedOutline("folder", collectionKey);

export const fetchDocumentOutline = async (
  sourceHash: string,
  signal?: AbortSignal
): Promise<DocumentOutlineResponse> =>
  fetchCachedOutline(
    "document",
    sourceHash,
    () => fetch(apiUrl(`/api/source/${encodeURIComponent(sourceHash)}/outline`), signal ? { signal } : undefined),
    signal
  );

export const fetchFolderOutline = async (
  collectionKey: string,
  signal?: AbortSignal
): Promise<DocumentOutlineResponse> =>
  fetchCachedOutline(
    "folder",
    collectionKey,
    () =>
      fetch(
        apiUrl(`/api/zotero/collections/${encodeURIComponent(collectionKey)}/outline`),
        signal ? { signal } : undefined
      ),
    signal
  );

// ========== arXiv Related Articles API (PRD-0905) ==========

export interface ArxivPaper {
  title: string;
  abstract: string;
  authors: string[];
  keywords: string[];
  url: string;
}

export interface ArxivResponse {
  papers: ArxivPaper[];
  query_used: string;
  cached: boolean;
}

export const fetchArxivRelatedArticles = async (params: {
  texts?: string[];
  clusterId?: string;
}): Promise<ArxivResponse> => {
  const response = await fetch(apiUrl("/api/arxiv/related-articles"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      texts: params.texts,
      cluster_id: params.clusterId
    })
  });
  
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const { message } = parseApiError(data, "Error fetching arXiv articles");
    throw new Error(message);
  }
  
  return response.json();
};
