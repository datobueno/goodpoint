export type Slide = {
  id: string;
  title: string;
  sourceTerm: string;
  createdAt: string;
  article?: string;
  pdf_hash?: string;
  page?: number;
  lineStart?: number | null;
  lineEnd?: number | null;
  positionConfidence?: "linea_unica" | "multilinea" | "sin_linea" | "exacta" | "aprox";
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
