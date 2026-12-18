export type Slide = {
  id: string;
  title: string;
  sourceTerm: string;
  createdAt: string;
  article?: string;
  pdf_hash?: string;
  zotero_item_key?: string;
  zotero_attachment_key?: string;
  page?: number;
  lineStart?: number | null;
  lineEnd?: number | null;
  positionConfidence?: "linea_unica" | "multilinea" | "sin_linea" | "exacta" | "aprox" | "annotation";
  embedding_text?: string;  // PRD-0300
  color_hex?: string;  // Color del highlight en formato hex
  isParagraphStart?: boolean;  // Si el highlight está al inicio de un párrafo
  highlight_parts?: string[];  // Partes individuales del highlight concatenado
  paragraph?: number;
  clusterId?: string;
  clusterName?: string;
  clusterColor?: string;
  spaceIds?: string[];  // IDs of spaces this highlight belongs to
};

export type SourceListItem = {
  pdf_hash?: string | null;
  source: string;
  highlight_count: number;
  title?: string | null;
  year?: number | null;
  metadata_status?: string | null;
};

export type ZoteroStatus =
  | "disconnected"
  | "syncing"
  | "processing"
  | "connected"
  | "degraded"
  | "error";

export type ZoteroProcessingStatus =
  | "missing_attachment"
  | "indexed"
  | "annotations_loading"
  | "annotations_loaded"
  | "materializing"
  | "materialized"
  | "annotations_failed"
  | "materialization_failed";

export type ZoteroStatusResponse = {
  provider: "zotero";
  status: ZoteroStatus;
  library_id?: string | null;
  username?: string | null;
  permission_scope: "read";
  last_synced_at?: string | null;
  last_error?: string | null;
  pdfs_queued: number;
  pdfs_processed: number;
  pdfs_failed: number;
  highlights_extracted: number;
  processing_in_progress: boolean;
};

export type ZoteroSyncResponse = {
  provider: "zotero";
  status: ZoteroStatus;
  library_id: string;
  last_synced_at?: string | null;
  collections_synced: number;
  items_synced: number;
  pdfs_queued: number;
  pdfs_processed: number;
  pdfs_failed: number;
  highlights_extracted: number;
  processing_in_progress: boolean;
};

export type ZoteroItemNode = {
  type: "item";
  key: string;
  title: string;
  subtitle?: string | null;
  item_type?: string | null;
  has_pdf_attachment: boolean;
  processing_status: ZoteroProcessingStatus;
  url?: string | null;
  attachment_key?: string | null;
  pdf_hash?: string | null;
  highlight_count: number;
};

export type ZoteroCollectionNode = {
  type: "collection";
  key: string;
  name: string;
  item_count: number;
  processed_item_count: number;
  processing_item_count: number;
  highlight_count: number;
  children: ZoteroTreeNode[];
};

export type ZoteroTreeNode = ZoteroCollectionNode | ZoteroItemNode;

export type ZoteroTreeResponse = {
  status: ZoteroStatus;
  last_synced_at?: string | null;
  nodes: ZoteroTreeNode[];
};

export type HighlightCluster = {
  id: string;
  name: string;
  color?: string;
  count?: number;
  createdAt?: string;
};

export type DetectedColor = {
  hex: string;
  defaultName: string;
  userName?: string;
  count?: number;
};

export type CreateHighlightPayload = {
  highlightedText: string;
  embeddedText: string;
  line: number;
  source: string;
  color: string;
  pdfHash?: string;
  page?: number;
  spaceId?: string;
  spaceIds?: string[];
};
