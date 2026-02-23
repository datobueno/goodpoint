/**
 * API Client - Centralized API calls
 */

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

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
  }>;
};

export const fetchSourceList = async (): Promise<SourceListResponse> => {
  const response = await fetch(`${API_BASE}/api/source/list`);
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

// ========== Highlights API ==========

export const fetchHighlights = async (pdfHash?: string) => {
  const url = pdfHash
    ? `${API_BASE}/api/highlights?pdf_hash=${encodeURIComponent(pdfHash)}`
    : `${API_BASE}/api/highlights?allow_cached=true`;
  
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
  const response = await fetch(`${API_BASE}/api/highlights`, {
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
  const response = await fetch(`${API_BASE}/api/highlights/${highlightId}/color`, {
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
  const response = await fetch(`${API_BASE}/api/highlights/${highlightId}`, {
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
}) => {
  const searchParams = new URLSearchParams();
  if (params.query) searchParams.set("q", params.query);
  if (params.sources) searchParams.set("sources", params.sources);
  if (params.colors) searchParams.set("colors", params.colors);
  if (params.pages) searchParams.set("pages", params.pages);
  if (params.fuzzyThreshold) searchParams.set("fuzzy_threshold", params.fuzzyThreshold.toString());

  const response = await fetch(`${API_BASE}/api/search-highlights?${searchParams}`);
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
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

    xhr.open("POST", `${API_BASE}/api/process-pdfs`);
    xhr.send(formData);
  });
};

// ========== Clusters API ==========

export const fetchClusters = async () => {
  const response = await fetch(`${API_BASE}/api/clusters`);
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const createCluster = async (name?: string) => {
  const response = await fetch(`${API_BASE}/api/create-cluster`, {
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
  const response = await fetch(`${API_BASE}/api/update-cluster/${clusterId}`, {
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
    `${API_BASE}/api/source-content?pdf_hash=${encodeURIComponent(pdfHash)}&page=${page}`
  );
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

export const fetchSourceFullContent = async (sourceHash: string) => {
  const response = await fetch(
    `${API_BASE}/api/source/${encodeURIComponent(sourceHash)}`
  );
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
};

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
  const response = await fetch(`${API_BASE}/api/arxiv/related-articles`, {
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
