import argparse
import hashlib
import os
import pickle
import re
import unicodedata
from collections import defaultdict

import fitz  # PyMuPDF

try:
    from openpyxl import Workbook
except ImportError as exc:
    raise SystemExit("Falta la dependencia 'openpyxl'. Instálala con: pip install openpyxl") from exc

try:
    from docx import Document
except ImportError as exc:
    raise SystemExit("Falta la dependencia 'python-docx'. Instálala con: pip install python-docx") from exc


# ========== Document Structure Cache ==========
STRUCTURE_CACHE_DIR = 'generated/structures_cache'


def get_pdf_hash(pdf_path: str) -> str:
    """
    Calcula MD5 hash del PDF para cache key.
    
    Args:
        pdf_path: Ruta al PDF
    
    Returns:
        Hash MD5 hex (32 caracteres)
    """
    with open(pdf_path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def extract_paragraph_context(page, highlight_rect, max_chars=2000):
    """
    IMP-BE-0305: Extrae párrafo completo que contiene el highlight.
    Retorna texto del párrafo limitado a max_chars.
    """
    try:
        text_dict = page.get_text("dict")
        blocks = text_dict.get("blocks", [])
        
        # Buscar bloque que contiene el highlight
        for block in blocks:
            if "lines" not in block:
                continue
            
            block_rect = fitz.Rect(block["bbox"])
            if not highlight_rect.intersects(block_rect):
                continue
            
            # Extraer todo el texto del bloque
            block_text = ""
            for line in block["lines"]:
                for span in line.get("spans", []):
                    block_text += span.get("text", "") + " "
            
            block_text = block_text.strip()
            
            # Limitar a max_chars
            if len(block_text) > max_chars:
                block_text = block_text[:max_chars]
            
            return block_text if block_text else None
        
        return None
        
    except Exception as e:
        print(f"[extract_paragraph_context] Error: {e}")
        return None


def extract_highlights_by_color(pdf_path, context_window=10):
    """
    Extrae highlights con texto y contexto (±context_window palabras).
    context_window=10 → 10 palabras antes + highlight + 10 palabras después.
    Devuelve una lista de dicts con color, texto, contexto, página, bloque y líneas.
    """
    doc = fitz.open(pdf_path)
    highlights = []

    for page_num, page in enumerate(doc):
        blocks = page.get_text("blocks")
        block_rects = [fitz.Rect(b[:4]) for b in blocks]
        words = page.get_text("words")
        
        # Extraer líneas de texto con sus rectángulos para cálculo de line_start/line_end
        text_dict = page.get_text("dict")
        lines_on_page = []
        for block in text_dict.get("blocks", []):
            if "lines" in block:
                for line in block["lines"]:
                    line_rect = fitz.Rect(line["bbox"])
                    lines_on_page.append(line_rect)
        
        annot = page.first_annot
        while annot:
            try:
                if annot.type[0] == 8:  # highlight
                    quadpoints = annot.vertices
                    color = annot.colors.get("stroke", (0, 0, 0))
                    rgb_color = tuple(int(c * 255) for c in color)

                    sentences = []
                    ctx_indices = []
                    for i in range(0, len(quadpoints), 4):
                        rect = fitz.Quad(quadpoints[i:i+4]).rect
                        sentence = " ".join(w[4] for w in words if fitz.Rect(w[:4]).intersects(rect))
                        if sentence.strip():
                            sentences.append((page_num + 1, sentence))
                        idxs = [idx for idx, w in enumerate(words) if fitz.Rect(w[:4]).intersects(rect)]
                        ctx_indices.extend(idxs)

                    if sentences:
                        page_ref = sentences[0][0]
                        combined_text = " ".join(text for _, text in sentences)
                        if ctx_indices:
                            start = max(0, min(ctx_indices) - context_window)
                            end = min(len(words), max(ctx_indices) + context_window + 1)
                            context_text = " ".join(w[4] for w in words[start:end])
                        else:
                            context_text = combined_text

                        # Encontrar el mejor bloque (usar bloques con líneas)
                        blocks_with_lines = [b for b in text_dict.get("blocks", []) if "lines" in b]
                        best_block_idx = None
                        best_overlap = 0
                        for idx, block in enumerate(blocks_with_lines):
                            brect = fitz.Rect(block["bbox"])
                            intersection = brect & fitz.Quad(quadpoints[:4]).rect
                            overlap_area = intersection.get_area() if intersection.is_valid else 0
                            if overlap_area > best_overlap:
                                best_overlap = overlap_area
                                best_block_idx = idx

                        # Obtener posición vertical para agrupar por proximidad
                        highlight_rect = fitz.Quad(quadpoints[:4]).rect
                        y_position = highlight_rect.y0
                        
                        # IMP-BE-0305: Extraer full_text (párrafo completo)
                        full_text = extract_paragraph_context(page, highlight_rect)
                        if not full_text:
                            full_text = combined_text  # Fallback
                        
                        # KS-0219: Calcular line_start y line_end
                        line_start = None
                        line_end = None
                        position_confidence = "sin_linea"
                        
                        if lines_on_page:
                            intersecting_lines = []
                            for line_idx, line_rect in enumerate(lines_on_page):
                                if highlight_rect.intersects(line_rect):
                                    intersecting_lines.append(line_idx + 1)  # 1-indexed
                            
                            if intersecting_lines:
                                line_start = min(intersecting_lines)
                                line_end = max(intersecting_lines)
                                if line_start == line_end:
                                    position_confidence = "linea_unica"
                                else:
                                    position_confidence = "multilinea"
                        
                        # ========== DETECTAR INICIO DE PÁRRAFO ==========
                        is_paragraph_start = False
                        
                        # Heurística 1 SIMPLE: Primera línea de la página
                        if line_start == 1:
                            is_paragraph_start = True
                        
                        # Heurística 2: Primeras 2 líneas de la página Y empieza con mayúscula
                        if not is_paragraph_start and line_start and line_start <= 2:
                            text_stripped = combined_text.strip()
                            if text_stripped and len(text_stripped) >= 10 and text_stripped[0].isupper():
                                is_paragraph_start = True
                        
                        # Heurística 3: El highlight está en los primeros 100 caracteres del bloque
                        if not is_paragraph_start and best_block_idx is not None and blocks:
                            try:
                                block_text = blocks[best_block_idx][4] if best_block_idx < len(blocks) else ""
                                if block_text:
                                    # Normalizar y comparar
                                    block_start = block_text.strip().lower()[:100]
                                    highlight_clean = combined_text.strip().lower()[:40]
                                    
                                    # Si el highlight aparece en los primeros 100 chars del bloque
                                    if highlight_clean and block_start and highlight_clean[:25] in block_start:
                                        is_paragraph_start = True
                            except (IndexError, AttributeError, TypeError):
                                pass
                        
                        # Heurística 4: Empieza con mayúscula Y está al inicio de su línea
                        if not is_paragraph_start and combined_text and line_start:
                            text_stripped = combined_text.strip()
                            if len(text_stripped) >= 15 and text_stripped[0].isupper():
                                # Contar palabras ANTES en la misma altura Y (misma línea)
                                words_before_in_line = [w for w in words 
                                                       if abs(fitz.Rect(w[:4]).y0 - highlight_rect.y0) < 3
                                                       and w[0] < highlight_rect.x0 - 5]  # A la izquierda del highlight
                                
                                # Si no hay palabras antes en la línea → es inicio
                                if len(words_before_in_line) == 0:
                                    is_paragraph_start = True

                        highlights.append(
                            {
                                "rgb": rgb_color,
                                "pagina": page_ref,
                                "texto": combined_text,
                                "contexto": context_text,
                                "full_text": full_text,  # IMP-BE-0305
                                "block_idx": best_block_idx,
                                "y_pos": y_position,
                                "line_start": line_start,
                                "line_end": line_end,
                                "position_confidence": position_confidence,
                                "is_paragraph_start": is_paragraph_start,  # NUEVO
                            }
                        )
            except (AssertionError, ValueError) as exc:
                print(f"[extract_highlights_by_color] anotación inválida en página {page_num + 1}: {exc}")
            except Exception as exc:
                print(f"[extract_highlights_by_color] error inesperado en página {page_num + 1}: {exc}")
            finally:
                annot = annot.next

    return highlights


def process_folder(folder_path, conceptos=None, umbral=0.75):
    print(f"Iniciando procesamiento de archivos PDF en: {folder_path}")
    aggregated = {}  # articulo -> entradas

    def rgb_to_name(rgb):
        from math import sqrt

        base_colors = {
            "Interesante": (255, 212, 0),
            "Buscar": (255, 102, 102),
            "Término clave": (95, 178, 54),
            "Ejemplo": (0, 0, 255),
            "Naranja": (255, 165, 0),
            "Púrpura": (128, 0, 128),
            "Cian": (0, 255, 255),
            "Rosa": (255, 192, 203),
            "Negro": (0, 0, 0),
            "Blanco": (255, 255, 255),
            "Gris": (128, 128, 128),
        }

        def color_distance(c1, c2):
            return sqrt(sum((a - b) ** 2 for a, b in zip(c1, c2)))

        closest_color = min(base_colors.items(), key=lambda item: color_distance(rgb, item[1]))
        return closest_color[0]

    def normalize_label(value: str) -> str:
        normalized = unicodedata.normalize("NFD", str(value)).strip().lower()
        return re.sub(r"[\u0300-\u036f]", "", normalized)

    def should_group_interesante(value: str) -> bool:
        return normalize_label(value) == "interesante"

    def merge_text(existing: str, incoming: str) -> str:
        if not existing:
            return incoming
        if not incoming:
            return existing
        return f"{existing} [...] {incoming}"

    for filename in os.listdir(folder_path):
        if not filename.lower().endswith(".pdf"):
            continue
        pdf_path = os.path.join(folder_path, filename)
        print(f"Procesando: {filename}")
        highlights = extract_highlights_by_color(pdf_path)
        articulo = os.path.splitext(filename)[0]
        entries = aggregated.setdefault(articulo, [])
        raw_entries = []
        for item in sorted(highlights, key=lambda h: (h["pagina"], h.get("y_pos", 0))):
            color_label = rgb_to_name(item["rgb"])
            raw_entries.append(
                {
                    "color": color_label,
                    "pagina": item["pagina"],
                    "texto": item["texto"],
                    "contexto": item.get("contexto", item["texto"]),
                    "full_text": item.get("full_text", item["texto"]),  # IMP-BE-0305
                    "block_idx": item.get("block_idx"),
                    "y_pos": item.get("y_pos", 0),
                    "line_start": item.get("line_start"),
                    "line_end": item.get("line_end"),
                    "position_confidence": item.get("position_confidence", "sin_linea"),
                    "is_paragraph_start": item.get("is_paragraph_start", False),  # CRÍTICO: incluir is_paragraph_start
                }
            )
        grouped_entries = []
        prev_page = None
        prev_y_pos = None
        PROXIMITY_THRESHOLD = 80  # Píxeles - subrayados más cercanos que esto se consideran del mismo párrafo
        
        for entry in raw_entries:
            current_page = entry["pagina"]
            current_y = entry.get("y_pos", 0)
            
            # Solo agrupa "Interesante" consecutivos cercanos verticalmente (mismo párrafo)
            if (should_group_interesante(entry["color"]) and 
                current_page == prev_page and 
                prev_y_pos is not None and
                abs(current_y - prev_y_pos) <= PROXIMITY_THRESHOLD and
                len(grouped_entries) > 0 and
                should_group_interesante(grouped_entries[-1]["color"])):
                # Agrupa con el anterior
                # Texto: agrupa con [...] para mostrar que son múltiples highlights
                grouped_entries[-1]["texto"] = merge_text(grouped_entries[-1]["texto"], entry["texto"])
                # Contexto: NO agrupa - mantiene el contexto original del primero
                # Como están en el mismo párrafo, las ventanas de ±10 palabras se solapan
                # y el contexto del primero naturalmente incluye los siguientes
                # (NO hacer: grouped_entries[-1]["contexto"] = merge_text(...))
                # Marcar que este highlight fue agrupado
                grouped_entries[-1]["was_grouped"] = True
            else:
                # Nueva entrada
                grouped_entries.append(entry)
            
            # Actualiza para la próxima iteración
            if should_group_interesante(entry["color"]):
                prev_page = current_page
                prev_y_pos = current_y
            else:
                prev_page = None
                prev_y_pos = None

        seq = 0
        for entry in grouped_entries:
            seq += 1
            entry["seq"] = seq
            entry.pop("block_idx", None)
            entry.pop("y_pos", None)
            entries.append(entry)

    if not aggregated:
        print("No se encontraron PDF o no hay highlights.")
        return

    # Crear Excel
    wb = Workbook()
    default_sheet = wb.active
    wb.remove(default_sheet)
    for idx, (articulo, entries) in enumerate(sorted(aggregated.items()), start=1):
        ws = wb.create_sheet(title=f"{idx}_{articulo}")
        ws.append(["Pagina", "Color", "Texto", "LineStart", "LineEnd", "PositionConfidence"])
        for entry in entries:
            ws.append([
                entry["pagina"], 
                entry["color"], 
                f"[{idx}.{entry['seq']}] {entry['texto']}",
                entry.get("line_start", ""),
                entry.get("line_end", ""),
                entry.get("position_confidence", "sin_linea")
            ])
        ws.auto_filter.ref = ws.dimensions

    excel_path = os.path.join(folder_path, "resumen_highlights.xlsx")
    wb.save(excel_path)
    print(f"Guardado Excel: {excel_path}")
    
    # Generar highlights.json con esquema normalizado de la API
    import json
    
    def rgb_to_hex(rgb_tuple):
        """Convierte RGB tuple a hex string."""
        return f"#{rgb_tuple[0]:02x}{rgb_tuple[1]:02x}{rgb_tuple[2]:02x}"
    
    def color_name_to_rgb(color_name: str):
        """Mapea nombre de color a RGB."""
        color_map = {
            "interesante": (255, 212, 0),
            "buscar": (255, 102, 102),
            "término clave": (95, 178, 54),
            "termino clave": (95, 178, 54),
            "ejemplo": (0, 0, 255),
            "naranja": (255, 165, 0),
            "púrpura": (128, 0, 128),
            "purpura": (128, 0, 128),
            "cian": (0, 255, 255),
            "rosa": (255, 192, 203),
            "negro": (0, 0, 0),
            "blanco": (255, 255, 255),
            "gris": (128, 128, 128),
        }
        normalized = color_name.strip().lower()
        return color_map.get(normalized, (255, 212, 0))  # Default: amarillo
    
    normalized_highlights = []
    for articulo, entries in aggregated.items():
        for entry in entries:
            # ID único: articulo-seq
            highlight_id = f"{articulo}-{entry['seq']}"
            
            # Texto highlightado (sin prefijo [N.N])
            texto_raw = entry['texto']
            texto_clean = re.sub(r'^\s*\[\d+(?:\.\d+)?\]\s*', '', texto_raw).strip()
            
            # Normalizar: misma lógica que el normalizador de embedded_text del backend
            def normalize_line_breaks(text):
                if not text:
                    return text
                # Une palabras partidas: be-\nhaviour → behaviour Y be- haviour → behaviour
                normalized = re.sub(r'-\s*\n\s*', '', text)  # Con salto de línea
                normalized = re.sub(r'-\s+', '', normalized)  # Sin salto (be- haviour → behaviour)
                # Saltos de línea → espacio
                normalized = re.sub(r'\s*\n\s*', ' ', normalized)
                # Normalizar guiones largos
                normalized = normalized.replace('–', '—')
                normalized = re.sub(r'\s*—\s*', '—', normalized)
                # Quitar espacios antes de puntuación
                normalized = re.sub(r'\s+([.,;:!?])', r'\1', normalized)
                # Colapsar espacios múltiples
                normalized = re.sub(r'\s+', ' ', normalized)
                return normalized.strip()
            
            texto_clean = normalize_line_breaks(texto_clean)
            
            # Para highlights agrupados: mantener los [...] en highlighted_text
            texto_for_highlight = texto_clean
            
            # Color y hex
            color_name = entry['color']
            try:
                rgb = color_name_to_rgb(color_name)
                color_hex = rgb_to_hex(rgb)
            except Exception:
                color_hex = None
            
            # Embedded text: usar contexto de palabras (±context_window) calculado en extract_highlights_by_color
            raw_context = entry.get('contexto') or entry.get('embedding_text') or entry.get('embedded_text') or texto_clean
            
            # CRÍTICO: Normalizar el embedded_text con la MISMA función
            embedded_text = normalize_line_breaks(raw_context)
            
            # Source (articulo.pdf)
            source = f"{articulo}.pdf"
            
            normalized_highlights.append({
                "id": highlight_id,
                "highlighted_text": texto_for_highlight,  # Primer highlight si agrupado, completo si individual
                "embedded_text": embedded_text,
                "color": color_name,
                "color_hex": color_hex,
                "source": source,
                "page": entry.get('pagina'),
                "line_start": entry.get('line_start'),
                "line_end": entry.get('line_end'),
                "position_confidence": entry.get('position_confidence', 'sin_linea'),
                "is_paragraph_start": entry.get('is_paragraph_start', False)  # NUEVO
            })
    
    # Guardar highlights.json (fuente de verdad)
    highlights_json_path = os.path.join(folder_path, "highlights.json")
    with open(highlights_json_path, 'w', encoding='utf-8') as f:
        json.dump(normalized_highlights, f, indent=2, ensure_ascii=False)
    print(f"✓ Guardado highlights.json: {highlights_json_path} ({len(normalized_highlights)} highlights)")
    
    # Guardar también metadata.json para compatibilidad
    metadata_highlights = []
    for articulo, entries in aggregated.items():
        for entry in entries:
            metadata_highlights.append({
                'id': f'{articulo}-{entry["seq"]}',
                'text': entry['texto'],
                'full_text': entry.get('full_text', entry['texto']),
                'color': entry['color'].lower(),
                'page': entry.get('pagina'),
                'line_start': entry.get('line_start'),
                'line_end': entry.get('line_end')
            })
    
    metadata_path = os.path.join('generated', 'highlights_metadata.json')
    os.makedirs('generated', exist_ok=True)
    with open(metadata_path, 'w', encoding='utf-8') as f:
        json.dump({'highlights': metadata_highlights}, f, indent=2, ensure_ascii=False)
    print(f"✓ Guardado metadata: {metadata_path} ({len(metadata_highlights)} highlights)")

    # Crear DOCX por concepto (si hay conceptos)
    if conceptos:
        try:
            from sentence_transformers import SentenceTransformer
            from sklearn.metrics.pairwise import cosine_similarity
        except ImportError as exc:
            print("Faltan dependencias para conceptos (sentence-transformers, scikit-learn).")
            return

        model = SentenceTransformer("all-MiniLM-L6-v2")
        seed_embs = model.encode(conceptos, normalize_embeddings=True)

        all_entries = []
        for art_idx, (articulo, entries) in enumerate(sorted(aggregated.items()), start=1):
            for e in entries:
                all_entries.append(
                    {
                        "color": e["color"],
                        "texto": f"[{art_idx}.{e['seq']}] {e['texto']}",
                        "contexto": re.sub(r"\[\d+\.\d+\]\s*", "", e.get("contexto", e["texto"])),
                    }
                )

        entry_embs = model.encode([e["contexto"] for e in all_entries], normalize_embeddings=True)

        for c_idx, concept in enumerate(conceptos):
            doc = Document()
            doc.add_heading(concept, level=1)
            buckets = defaultdict(list)
            for emb, entry in zip(entry_embs, all_entries):
                sim = float(cosine_similarity(seed_embs[c_idx].reshape(1, -1), emb.reshape(1, -1)).ravel()[0])
                if sim >= umbral:
                    buckets[entry["color"]].append(entry["texto"])
            if not buckets:
                doc.add_paragraph("(sin datos)")
            else:
                for section in ["Interesante", "Ejemplo", "Término clave", "Buscar"]:
                    textos = buckets.get(section, [])
                    if not textos:
                        continue
                    doc.add_paragraph(section + ":")
                    doc.add_paragraph(". [...] ".join(t.rstrip(".") for t in textos) + ".")
            doc_path = os.path.join(folder_path, f"{concept}.docx")
            doc.save(doc_path)
            print(f"Guardado DOCX: {doc_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extrae highlights a Excel y DOCX por conceptos.")
    parser.add_argument("carpeta", help="Carpeta con PDFs")
    parser.add_argument("--conceptos", default="", help="Lista de conceptos separados por coma")
    parser.add_argument("--umbral", type=float, default=0.75, help="Umbral coseno para asignar concepto")
    args = parser.parse_args()

    conceptos = [c.strip() for c in args.conceptos.split(",") if c.strip()]
    process_folder(args.carpeta, conceptos=conceptos, umbral=args.umbral)


def extract_full_text_structure(pdf_path: str, use_cache: bool = True) -> dict:
    """
    Extrae estructura completa del PDF con cache opcional.
    
    Args:
        pdf_path: Ruta al archivo PDF
        use_cache: Si True, usa cache; si False, siempre procesa
    
    Returns:
        dict con estructura:
        {
            'pages': [
                {
                    'page_num': int,
                    'width': float,
                    'height': float,
                    'blocks': [
                        {
                            'bbox': [x0, y0, x1, y1],
                            'lines': [
                                {
                                    'bbox': [x0, y0, x1, y1],
                                    'spans': [
                                        {
                                            'text': str,
                                            'font': str,
                                            'size': float,
                                            'color': int,
                                            'flags': int,
                                            'bbox': [x0, y0, x1, y1]
                                        }
                                    ]
                                }
                            ]
                        }
                    ]
                }
            ]
        }
    """
    # Calcular hash para cache key
    pdf_hash = get_pdf_hash(pdf_path)
    cache_path = os.path.join(STRUCTURE_CACHE_DIR, f'{pdf_hash}.pkl')
    
    # Intentar leer de cache
    if use_cache and os.path.exists(cache_path):
        try:
            with open(cache_path, 'rb') as f:
                return pickle.load(f)
        except Exception as e:
            print(f'[cache] Error leyendo cache: {e}, regenerando...')
    
    # Procesar PDF
    doc = fitz.open(pdf_path)
    pages_data = []
    
    for page_num, page in enumerate(doc):
        text_dict = page.get_text('dict')
        
        page_data = {
            'page_num': page_num + 1,
            'width': page.rect.width,
            'height': page.rect.height,
            'blocks': []
        }
        
        for block in text_dict.get('blocks', []):
            # Solo bloques de texto (type=0), ignorar imágenes
            if block.get('type') != 0:
                continue
            
            block_data = {
                'bbox': block['bbox'],
                'lines': []
            }
            
            for line in block.get('lines', []):
                line_data = {
                    'bbox': line['bbox'],
                    'spans': []
                }
                
                for span in line.get('spans', []):
                    line_data['spans'].append({
                        'text': span.get('text', ''),
                        'font': span.get('font', ''),
                        'size': span.get('size', 12),
                        'color': span.get('color', 0),
                        'flags': span.get('flags', 0),
                        'bbox': span.get('bbox', [])
                    })
                
                block_data['lines'].append(line_data)
            
            page_data['blocks'].append(block_data)
        
        pages_data.append(page_data)
    
    doc.close()
    
    structure = {'pages': pages_data}
    
    # Guardar en cache
    try:
        os.makedirs(STRUCTURE_CACHE_DIR, exist_ok=True)
        with open(cache_path, 'wb') as f:
            pickle.dump(structure, f)
    except Exception as e:
        print(f'[cache] Error guardando cache: {e}')
    
    return structure
