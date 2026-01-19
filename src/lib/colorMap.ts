const COLOR_HEX_MAP: Record<string, string> = {
  "interesante": "#FFD400",
  "buscar": "#FF6666",
  "termino clave": "#5FB236",
  "término clave": "#5FB236",
  "ejemplo": "#0000FF",
  "naranja": "#FFA500",
  "purpura": "#800080",
  "púrpura": "#800080",
  "cian": "#00FFFF",
  "rosa": "#FFC0CB",
  "negro": "#000000",
  "blanco": "#FFFFFF",
  "gris": "#808080",
  "verde": "#22C55E",
  "rojo": "#EF4444",
  "amarillo": "#FACC15",
  "azul": "#3B82F6"
};

const HEX_COLOR_RE = /^#([0-9a-f]{3}){1,2}$/i;

export const mapColorToHex = (colorName: string): string => {
  const trimmed = (colorName || "").trim();
  if (!trimmed) return "#FFD400";
  if (HEX_COLOR_RE.test(trimmed)) {
    return trimmed;
  }
  const normalized = trimmed.toLowerCase();
  return COLOR_HEX_MAP[normalized] || "#FFD400";
};
