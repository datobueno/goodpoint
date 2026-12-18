---
id: PRD-0001-pdf-rag-search
kind: PRD
source_file: 001-prd-pdf-rag-search.yaml
tags:
  - goodpoint-map
  - prd
---

# PRD-0001-pdf-rag-search

- Hub: [[Goodpoint Map]]
- Raw copy: [_raw/specs/001-prd-pdf-rag-search.yaml](_raw/specs/001-prd-pdf-rag-search.yaml)
- Stories: [[STORY-0001-01]], [[STORY-0001-02]], [[STORY-0001-03]]

## Source Snapshot

```yaml
id: "PRD-0001-pdf-rag-search"
version: "1.0.0"

what:
  problem: "Búsqueda manual ineficiente en PDFs para encontrar extractos relevantes sobre conceptos específicos (ej. accountability). Los usuarios solo pueden buscar en highlights subrayados, perdiendo contenido no marcado que podría ser relevante."
  solution: "Sistema RAG que indexa TODO el contenido de los PDFs (no solo highlights) en chunks semánticos y devuelve extractos relevantes mediante búsqueda híbrida (keyword + semántica) y reranking."

why:
  jtbd: "Cuando analizo múltiples PDFs, quiero encontrar rápidamente extractos relevantes sobre un concepto aunque no estén subrayados, para poder descubrir contenido clave que no identifiqué inicialmente."

who:
  - persona: "Investigador / diseñador"
    need: "Descubrir contenido relevante en PDFs que no fue subrayado o marcado durante la lectura inicial."

key_entities:
  - name: "PDF"
    description: "Documento fuente procesado"
    attributes: ["pdf_hash", "filename", "storage_path", "upload_date"]
    relationships: ["contiene → Block"]

  - name: "Block"
    description: "Fragmento de texto del contenido completo del PDF (párrafo, título, lista)"
    attributes: ["text", "page", "block_type", "pdf_hash", "embedding"]
    relationships: ["pertenece a → PDF", "tiene → Embedding"]

  - name: "Highlight"
    description: "Fragmento de texto subrayado por el usuario"
    attributes: ["id", "highlighted_text", "embedded_text", "color", "page", "line_start", "line_end", "pdf_hash"]
    relationships: ["pertenece a → PDF", "tiene → Embedding"]

  - name: "Embedding"
    description: "Vector semántico del block o highlight"
    attributes: ["vector[1024]", "model_version", "generated_at", "source_type"]
    relationships: ["deriva de → Block | Highlight"]

  - name: "Query"
    description: "Búsqueda del usuario"
    attributes: ["query_text", "filters", "threshold", "limit", "search_scope"]
    relationships: ["genera → Resultados"]

  - name: "Resultado"
    description: "Extracto relevante con score y metadata de origen"
    attributes: ["text", "similarity_score", "page", "source", "source_type", "match", "context"]
    relationships: ["deriva de → Block | Highlight"]

user_stories:
  - id: "US-0001-01"
    as_a: "investigador/diseñador"
    i_want: "buscar un concepto en TODO el contenido de los PDFs (no solo highlights)"
    so_that: "pueda descubrir contenido relevante que no subrayé durante la lectura"
    priority: "P1"

  - id: "US-0001-02"
    as_a: "usuario"
    i_want: "ver los extractos ordenados por score de relevancia"
    so_that: "pueda identificar los más importantes primero"
    priority: "P1"

  - id: "US-0001-03"
    as_a: "usuario"
    i_want: "saber de qué PDF y página viene cada extracto"
    so_that: "pueda validar la información en contexto"
    priority: "P1"

  - id: "US-0001-04"
    as_a: "usuario"
    i_want: "distinguir si un resultado viene de un highlight o del contenido general"
    so_that: "pueda priorizar lectura de lo que ya marqué como importante"
    priority: "P2"

acceptance_scenarios:
  - id: "AS-0001-01"
    given: "un conjunto de PDFs procesados con contenido indexado"
    when: "el usuario busca 'accountability' en /api/search"
    then: "el sistema devuelve extractos de TODO el contenido (highlights + blocks) ordenados por similarity_score en < 2s"
    story_ref: "US-0001-01"

  - id: "AS-0001-02"
    given: "múltiples coincidencias para una búsqueda"
    when: "se muestran los resultados"
    then: "están ordenados por relevance_score descendente"
    story_ref: "US-0001-02"

  - id: "AS-0001-03"
    given: "un resultado de búsqueda"
    when: "se muestra al usuario"
    then: "incluye source, page, text, similarity_score y source_type (block | highlight)"
    story_ref: "US-0001-03"

  - id: "AS-0001-04"
    given: "resultados mixtos (highlights y blocks)"
    when: "se muestran al usuario"
    then: "cada resultado indica claramente si es highlight o block del contenido general"
    story_ref: "US-0001-04"

  - id: "AS-0001-05"
    given: "búsqueda con resultados de highlights y blocks"
    when: "la UI recibe la respuesta"
    then: "puede separar resultados en dos secciones: 'En tus subrayados' y 'En el contenido'"
    story_ref: "US-0001-04"

# Ejemplo de Response JSON
# {
#   "results": {
#     "highlights": [
#       {
#         "id": "550e8400-e29b-41d4-a716-446655440000",
#         "text": "accountability in design practices",
#         "source_type": "highlight",
#         "is_highlighted": true,
#         "color": "interesante",
#         "page": 12,
#         "source": "Design_Justice.pdf",
#         "similarity_score": 0.92
#       }
#     ],
#     "blocks": [
#       {
#         "id": "block-001",
#         "text": "The concept of accountability refers to...",
#         "source_type": "block",
#         "is_highlighted": false,
#         "page": 8,
#         "source": "Design_Justice.pdf",
#         "similarity_score": 0.85
#       }
#     ]
#   },
#   "highlights_count": 1,
#   "blocks_count": 1,
#   "total": 2,
#   "query_time_ms": 145
# }

edge_cases:
  - id: "EC-0001-01"
    case: "PDF sin texto extraíble"
    expected_behavior: "se ignora o se marca como no procesable en la respuesta"

  - id: "EC-0001-02"
    case: "no hay coincidencias para la query"
    expected_behavior: "respuesta vacía con mensaje informativo y grouped_results vacío"

  - id: "EC-0001-03"
    case: "texto muy corto o irrelevante"
    expected_behavior: "reranker lo filtra o baja su score por debajo del threshold"

  - id: "EC-0001-04"
    case: "embeddings caché inválido o corrupto"
    expected_behavior: "fallback a generación desde cero con logging de advertencia"

  - id: "EC-0001-05"
    case: "PDF duplicado (mismo hash) ya procesado"
    expected_behavior: "reemplaza highlights existentes del mismo PDF"

functional_requirements:
  - id: "FR-0001-01"
    requirement: "extraer TODO el texto de PDFs usando PyMuPDF (no solo highlights)"
    priority: "MUST"
    story_refs: ["US-0001-01"]

  - id: "FR-0001-02"
    requirement: "dividir texto en blocks semánticos (párrafos, títulos, listas) con metadata (page, block_type)"
    priority: "MUST"
    story_refs: ["US-0001-01"]

  - id: "FR-0001-03"
    requirement: "generar embeddings con BAAI/bge-m3 (1024 dimensiones) para blocks y highlights"
    priority: "MUST"
    story_refs: ["US-0001-01"]

  - id: "FR-0001-04"
    requirement: "implementar búsqueda híbrida (fuzzy + semántica) sobre blocks + highlights"
    priority: "MUST"
    story_refs: ["US-0001-01"]

  - id: "FR-0001-05"
    requirement: "aplicar reranker para ordenar resultados por relevancia"
    priority: "MUST"
    story_refs: ["US-0001-02"]

  - id: "FR-0001-06"
    requirement: "devolver resultados en JSON estructurado con source_type (block | highlight) y campo is_highlighted"
    priority: "MUST"
    story_refs: ["US-0001-03", "US-0001-04"]

  - id: "FR-0001-06b"
    requirement: "respuesta debe incluir conteo separado: highlights_count y blocks_count"
    priority: "MUST"
    story_refs: ["US-0001-04"]

  - id: "FR-0001-07"
    requirement: "soportar filtrado por color (@interesante, @ejemplo) solo para highlights"
    priority: "SHOULD"
    story_refs: ["US-0001-01"]

  - id: "FR-0001-08"
    requirement: "soportar filtrado por fuente (@nombre_pdf)"
    priority: "SHOULD"
    story_refs: ["US-0001-01"]

  - id: "FR-0001-09"
    requirement: "generar caché de embeddings en background tras procesar PDFs"
    priority: "SHOULD"
    story_refs: ["US-0001-01"]

  - id: "FR-0001-10"
    requirement: "nuevo endpoint /api/search para búsqueda en contenido completo"
    priority: "MUST"
    story_refs: ["US-0001-01"]

success_criteria:
  - id: "SC-0001-01"
    metric: "tiempo de respuesta"
    target: "< 2s por query"
    measurement: "query_time_ms en response JSON"

  - id: "SC-0001-02"
    metric: "relevancia de resultados"
    target: ">= 80% resultados útiles en top 5"
    measurement: "evaluación manual sobre muestra de queries"

  - id: "SC-0001-03"
    metric: "precisión de extracción"
    target: ">= 95% texto correctamente extraído"
    measurement: "validación sobre muestra de PDFs procesados"

  - id: "SC-0001-04"
    metric: "separación UI de resultados"
    target: "100% de resultados correctamente etiquetados como highlight o block"
    measurement: "validación del campo is_highlighted en response JSON"
```
