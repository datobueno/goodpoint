import Papa from "papaparse";
import * as XLSX from "xlsx";

const KEY_COLUMNS = ["Key Terms catalogados", "Key terms catalogados", "Key Terms"];

const normalizeHeader = (value: unknown) => (value || "").toString().trim().toLowerCase();

const findKeyColumn = (headers: string[] | undefined | null) => {
  if (!headers) return null;
  return KEY_COLUMNS.find((col) => headers.includes(col)) || null;
};

const findColorColumn = (headers: string[] | undefined | null) => {
  if (!headers) return null;
  return headers.find((h) => normalizeHeader(h) === "color") || null;
};

const findTextColumn = (headers: string[] | undefined | null, exclude?: string | null) => {
  if (!headers) return null;
  const candidates = headers.filter((h) => h !== exclude);
  const exactTexto = candidates.find((h) => normalizeHeader(h) === "texto");
  if (exactTexto) return exactTexto;
  const text = candidates.find((h) => normalizeHeader(h) === "text");
  if (text) return text;
  return candidates[0] ?? null;
};

const stripAccents = (value: string) => value.normalize("NFD").replace(/\p{Diacritic}/gu, "");

const isKeyColor = (value: unknown) => {
  const norm = stripAccents((value || "").toString().trim().toLowerCase());
  return norm === "termino clave" || norm === "término clave" || norm.includes("termino clave");
};

const splitTermValue = (value: unknown): string[] => {
  if (value === undefined || value === null) return [];
  if (Array.isArray(value)) {
    return value.flatMap((entry) => splitTermValue(entry));
  }
  return String(value)
    .split(/[,;]/)
    .map((part) => part.trim())
    .filter(Boolean);
};

const dedupePreserveOrder = (terms: string[]) => {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const term of terms) {
    if (!seen.has(term)) {
      seen.add(term);
      result.push(term);
    }
  }
  return result;
};

const extractTermsFromRowsByKeyColumn = (
  rows: Record<string, unknown>[],
  keyColumn: string | null,
  options: { optional?: boolean } = {}
) => {
  const { optional = false } = options;
  if (!keyColumn) {
    if (optional) return [];
    throw new Error("No se encontró la columna 'Key Terms catalogados' (o 'Key Terms'). Revisa el encabezado exacto.");
  }

  const terms = rows.flatMap((row) => splitTermValue(row[keyColumn]));
  const cleaned = dedupePreserveOrder(terms.map((t) => t.trim()).filter(Boolean));

  if (!cleaned.length) {
    if (optional) return [];
    throw new Error("No se encontraron términos válidos en 'Key Terms catalogados'.");
  }

  return cleaned;
};

const extractTermsFromRowsByColor = (
  rows: Record<string, unknown>[],
  colorColumn: string,
  textColumn: string | null,
  options: { optional?: boolean } = {}
) => {
  const { optional = false } = options;
  const terms = rows
    .filter((row) => isKeyColor(row[colorColumn]))
    .flatMap((row) => splitTermValue(textColumn ? row[textColumn] : row[colorColumn]));

  const cleaned = dedupePreserveOrder(terms.map((t) => t.trim()).filter(Boolean));

  if (!cleaned.length) {
    if (optional) return [];
    throw new Error("No se encontraron filas con 'color' = 'término clave'.");
  }

  return cleaned;
};

const parseCsv = async (file: File) => {
  const text = await file.text();
  const result = Papa.parse(text, {
    header: true,
    skipEmptyLines: true
  });

  if (result.errors?.length) {
    throw new Error(`Error al leer CSV: ${result.errors[0].message}`);
  }

  const headers = result.meta.fields;
  const rows: Record<string, unknown>[] = (result.data || []).filter(
    (row: Record<string, unknown>) => Object.keys(row).length > 0
  );
  const colorColumn = findColorColumn(headers);

  if (colorColumn) {
    const textColumn = findTextColumn(headers, colorColumn);
    return extractTermsFromRowsByColor(rows, colorColumn, textColumn);
  }

  const keyColumn = findKeyColumn(headers);
  return extractTermsFromRowsByKeyColumn(rows, keyColumn);
};

const parseExcel = async (file: File) => {
  const arrayBuffer = await file.arrayBuffer();
  const workbook = XLSX.read(arrayBuffer, { type: "array" });
  if (!workbook.SheetNames.length) {
    throw new Error("El archivo está vacío.");
  }

  const collected: string[] = [];

  for (const sheetName of workbook.SheetNames) {
    const sheet = workbook.Sheets[sheetName];
    if (!sheet) continue;

    const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
      defval: "",
      raw: false
    });
    if (!rows.length) continue;

    const headers = Object.keys(rows[0] ?? {});
    const colorColumn = findColorColumn(headers);

    if (colorColumn) {
      const textColumn = findTextColumn(headers, colorColumn);
      const terms = extractTermsFromRowsByColor(rows, colorColumn, textColumn, { optional: true });
      collected.push(...terms);
      continue;
    }

    const keyColumn = findKeyColumn(headers);
    const terms = extractTermsFromRowsByKeyColumn(rows, keyColumn, { optional: true });
    collected.push(...terms);
  }

  const deduped = dedupePreserveOrder(collected);
  if (!deduped.length) {
    throw new Error("No se encontraron filas con 'color' = 'término clave' ni columnas Key Terms en ninguna hoja.");
  }
  return deduped;
};

const parseHighlightRowsCsv = async (file: File) => {
  const text = await file.text();
  const result = Papa.parse(text, {
    header: true,
    skipEmptyLines: true
  });

  if (result.errors?.length) {
    throw new Error(`Error al leer CSV: ${result.errors[0].message}`);
  }

  return (result.data || []).filter((row: Record<string, unknown>) => Object.keys(row).length > 0);
};

const parseHighlightRowsExcel = async (file: File) => {
  const arrayBuffer = await file.arrayBuffer();
  const workbook = XLSX.read(arrayBuffer, { type: "array" });
  if (!workbook.SheetNames.length) {
    throw new Error("El archivo está vacío.");
  }

  const collected: Record<string, unknown>[] = [];

  for (const sheetName of workbook.SheetNames) {
    const sheet = workbook.Sheets[sheetName];
    if (!sheet) continue;

    const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
      defval: "",
      raw: false
    });
    if (!rows.length) continue;
    collected.push(...rows);
  }

  return collected;
};

export const parseHighlightRows = async (file: File): Promise<Record<string, unknown>[]> => {
  const ext = (file.name.split(".").pop() || "").toLowerCase();
  if (ext === "csv") return parseHighlightRowsCsv(file);
  if (ext === "xlsx" || ext === "xls") return parseHighlightRowsExcel(file);

  throw new Error("Formato no soportado. Usa .csv, .xlsx o .xls.");
};

export const parseFile = async (file: File): Promise<string[]> => {
  const ext = (file.name.split(".").pop() || "").toLowerCase();
  if (ext === "csv") return parseCsv(file);
  if (ext === "xlsx" || ext === "xls") return parseExcel(file);

  throw new Error("Formato no soportado. Usa .csv, .xlsx o .xls.");
};
