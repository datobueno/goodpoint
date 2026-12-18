/**
 * useHighlights - Custom hook for highlights state management
 */
import { useState, useCallback } from "react";
import * as api from "../lib/api";

export type HighlightItem = {
  id?: string;
  text: string;
  color: string;
  colorHex?: string;
  article?: string;
  pdf_hash?: string;
  zotero_item_key?: string;
  zotero_attachment_key?: string;
  page?: number;
  lineStart?: number | null;
  lineEnd?: number | null;
  positionConfidence?: "linea_unica" | "multilinea" | "sin_linea" | "exacta" | "aprox" | "annotation";
  embedding_text?: string;
  isParagraphStart?: boolean;
  paragraph?: number;
  highlight_parts?: string[];
  clusterId?: string;
  clusterName?: string;
  clusterColor?: string;
};

type ApiHighlight = {
  id?: string;
  highlighted_text?: string;
  embedded_text?: string;
  color?: string;
  color_hex?: string;
  source?: string;
  article?: string;
  pdf_hash?: string;
  zotero_item_key?: string;
  zotero_attachment_key?: string;
  page?: number | null;
  line_start?: number | null;
  line_end?: number | null;
  position_confidence?: HighlightItem["positionConfidence"];
  embedding_text?: string;
  is_paragraph_start?: boolean;
  paragraph?: number;
  highlight_parts?: string[];
  cluster_id?: string;
  cluster_name?: string;
  cluster_color?: string;
  text?: string;
  colorHex?: string;
  lineStart?: number | null;
  lineEnd?: number | null;
  positionConfidence?: HighlightItem["positionConfidence"];
  embeddedText?: string;
  isParagraphStart?: boolean;
  clusterId?: string;
  clusterName?: string;
  clusterColor?: string;
};

export const normalizeHighlight = (item: ApiHighlight): HighlightItem => {
  const text = (item.highlighted_text ?? item.text ?? "").toString();
  const color = (item.color ?? "").toString();
  const colorHex = (item.color_hex ?? item.colorHex ?? "").toString();
  const article = (item.source ?? item.article ?? "").toString();
  const embeddingText = (item.embedded_text ?? item.embedding_text ?? item.embeddedText ?? "").toString();
  const lineStart = typeof item.line_start === "number" ? item.line_start : item.lineStart ?? null;
  const lineEnd = typeof item.line_end === "number" ? item.line_end : item.lineEnd ?? null;
  const positionConfidence = item.position_confidence ?? item.positionConfidence;
  const page = typeof item.page === "number" ? item.page : undefined;
  const clusterId = (item.cluster_id ?? item.clusterId ?? "").toString().trim();
  const clusterName = (item.cluster_name ?? item.clusterName ?? "").toString().trim();
  const clusterColor = (item.cluster_color ?? item.clusterColor ?? "").toString().trim();

  return {
    id: item.id,
    text,
    color,
    colorHex: colorHex || undefined,
    article: article || undefined,
    pdf_hash: item.pdf_hash,
    zotero_item_key: item.zotero_item_key,
    zotero_attachment_key: item.zotero_attachment_key,
    page,
    lineStart,
    lineEnd,
    positionConfidence,
    embedding_text: embeddingText || undefined,
    isParagraphStart: item.is_paragraph_start ?? item.isParagraphStart,
    paragraph: item.paragraph,
    highlight_parts: item.highlight_parts,
    clusterId: clusterId || undefined,
    clusterName: clusterName || undefined,
    clusterColor: clusterColor || undefined
  };
};

export const useHighlights = () => {
  const [highlights, setHighlights] = useState<HighlightItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchHighlights = useCallback(async (pdfHash?: string) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.fetchHighlights(pdfHash);
      const items = Array.isArray(data) ? data : [];
      setHighlights(items.map((item) => normalizeHighlight(item)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error loading highlights");
      setHighlights([]);
    } finally {
      setLoading(false);
    }
  }, []);

  return {
    highlights,
    loading,
    error,
    fetchHighlights,
    setHighlights
  };
};
