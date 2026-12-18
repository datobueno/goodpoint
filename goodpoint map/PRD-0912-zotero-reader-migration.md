---
id: PRD-0912-zotero-reader-migration
kind: PRD
source_file: 0912-prd-zotero-reader-migration.yaml
tags:
  - goodpoint-map
  - prd
---

# PRD-0912-zotero-reader-migration

- Hub: [[Goodpoint Map]]
- Raw copy: [_raw/specs/0912-prd-zotero-reader-migration.yaml](_raw/specs/0912-prd-zotero-reader-migration.yaml)
- Stories: [[STORY-0912-01]], [[STORY-0912-02]], [[STORY-0912-03]]

## Source Snapshot

```yaml
id: "PRD-0912-zotero-reader-migration"
version: "1.0.0"

what:
  problem: "La vista actual de `source` depende de texto parseado para renderizar el contenido principal del documento. Eso introduce errores visibles de layout, cortes de párrafo, ruido de figuras/tablas y una experiencia de lectura inferior a la del visor PDF de Zotero. Al mismo tiempo, el producto ya depende de capacidades propias que no pueden perderse, como búsqueda textual, highlights, navegación desde resultados y outline."
  solution: "Reemplazar la vista principal de `source` por un visor basado en Zotero Reader, manteniendo el backend actual como dueño del delivery de búsqueda, highlights, outline y navegación. El parser dejará de ser la fuente visual de lectura y pasará a servir como capa de indexado, recuperación y soporte estructural."

why:
  jtbd: "Cuando abro un documento, quiero leer y trabajar sobre el PDF real con una experiencia de visor robusta, sin perder la búsqueda, los highlights, el outline y los saltos de navegación que ya ofrece el producto."

who:
  - persona: "Investigador / lector intensivo"
    need: "Leer el PDF real con una experiencia visual estable y saltar rápido a resultados relevantes."
  - persona: "Usuario de Zotero"
    need: "Trabajar sobre el PDF con un reader familiar, manteniendo highlights y navegación desde colecciones y búsquedas."
  - persona: "Usuario que explora una carpeta"
    need: "Abrir documentos desde resultados de búsqueda u outline sin depender de texto parseado renderizado como contenido principal."

key_entities:
  - name: "ReaderHost"
    description: "Shell de la aplicación que incrusta Zotero Reader y coordina el documento activo."
    attributes: ["source_hash", "pdf_hash", "ready_state", "active_target", "reader_mode"]
    relationships: ["renderiza → DocumentPdf", "consume → ReaderPayload", "emite → ReaderEvents"]

  - name: "DocumentPdf"
    description: "PDF real mostrado en el visor."
    attributes: ["pdf_hash", "source", "pdf_url", "page_count"]
    relationships: ["contiene → Annotation", "contiene → OutlineNode"]

  - name: "ReaderPayload"
    description: "Contrato entregado por backend y consumido por el reader host."
    attributes: ["document", "annotations", "outline", "navigation_target", "capabilities"]
    relationships: ["describe → DocumentPdf", "incluye → Annotation", "incluye → OutlineNode"]

  - name: "Annotation"
    description: "Highlight o anotación asociada a un PDF."
    attributes: ["id", "pdf_hash", "page", "text", "color", "quote", "zotero_attachment_key?", "position_confidence?"]
    relationships: ["pertenece a → DocumentPdf", "puede originarse en → SearchResult"]

  - name: "SearchResult"
    description: "Resultado devuelto por búsqueda backend que debe abrir el reader en contexto."
    attributes: ["pdf_hash", "page", "text", "scope_keys", "anchor_text?", "annotation_id?"]
    relationships: ["navega a → DocumentPdf", "puede resolver → Annotation"]

  - name: "OutlineNode"
    description: "Nodo de esquema entregado por backend para navegación estructural."
    attributes: ["label", "level", "page_number", "document_pdf_hash", "approximate"]
    relationships: ["pertenece a → DocumentPdf", "navega a → ReaderHost"]

  - name: "ReaderNavigationTarget"
    description: "Destino de apertura que el shell resuelve sobre el reader."
    attributes: ["pdf_hash", "page?", "annotation_id?", "anchor_text?", "source_context"]
    relationships: ["abre → DocumentPdf"]

user_stories:
  - id: "US-0912-01"
    as_a: "lector"
    i_want: "ver el PDF real en la vista de source en lugar de texto parseado"
    so_that: "pueda leer con una experiencia visual fiable y trabajar directamente sobre el documento"
    priority: "P1"

  - id: "US-0912-02"
    as_a: "usuario de búsqueda"
    i_want: "abrir el reader desde un resultado y aterrizar en el contexto correcto"
    so_that: "la búsqueda siga siendo útil aunque el contenido principal ya no se renderice como texto parseado"
    priority: "P1"

  - id: "US-0912-03"
    as_a: "usuario de highlights"
    i_want: "seguir viendo y usando mis highlights en la nueva vista"
    so_that: "la migración del visor no rompa el trabajo que ya hago sobre anotaciones"
    priority: "P1"

  - id: "US-0912-04"
    as_a: "usuario de outline"
    i_want: "seguir abriendo el documento desde una sección del esquema"
    so_that: "mantenga la navegación estructural aunque cambie el visor"
    priority: "P1"

  - id: "US-0912-05"
    as_a: "equipo de producto"
    i_want: "mantener el backend como dueño del delivery de información"
    so_that: "la integración del reader no infle el frontend con lógica de negocio, parsing o búsqueda"
    priority: "P1"

acceptance_scenarios:
  - id: "AS-0912-01"
    given: "un source abierto con PDF disponible"
    when: "el usuario entra en la vista principal del documento"
    then: "la aplicación muestra el PDF en el reader y no una lectura principal basada en bloques de texto parseados"
    story_ref: "US-0912-01"

  - id: "AS-0912-02"
    given: "un resultado de búsqueda con `pdf_hash` y contexto de página o ancla"
    when: "el usuario abre el resultado"
    then: "el reader carga el documento correcto y navega al contexto más preciso disponible"
    story_ref: "US-0912-02"

  - id: "AS-0912-03"
    given: "un documento con highlights conocidos por el sistema"
    when: "el reader se inicializa"
    then: "las anotaciones visibles del producto siguen disponibles y accionables en la vista"
    story_ref: "US-0912-03"

  - id: "AS-0912-04"
    given: "un nodo del outline de documento o carpeta"
    when: "el usuario lo selecciona"
    then: "la aplicación abre el reader en el documento correspondiente y navega a la sección con el mejor target disponible"
    story_ref: "US-0912-04"

  - id: "AS-0912-05"
    given: "la migración del visor está completada"
    when: "se inspecciona el flujo de datos de búsqueda, outline y highlights"
    then: "el backend sigue resolviendo contratos y el frontend solo orquesta render y navegación"
    story_ref: "US-0912-05"

edge_cases:
  - id: "EC-0912-01"
    case: "PDF sin URL resoluble o sin archivo local disponible"
    expected_behavior: "mostrar estado de error/fallback claro sin intentar renderizar texto parseado como sustituto silencioso"

  - id: "EC-0912-02"
    case: "resultado de búsqueda sin rect exacto pero con página o `anchor_text`"
    expected_behavior: "abrir el reader y usar el mejor target disponible, degradando de annotation_id a anchor_text y luego a página"

  - id: "EC-0912-03"
    case: "documento con highlights del sistema que no encajan exactamente con el modelo interno del reader"
    expected_behavior: "mostrar las anotaciones con mapping compatible o degradar a navegación contextual sin perder el dato backend"

  - id: "EC-0912-04"
    case: "carpeta con varios documentos y outline agregado"
    expected_behavior: "cada click abre el documento correcto en el reader y no mezcla targets de distintos PDFs"

  - id: "EC-0912-05"
    case: "capacidad del reader no alineada con alguna funcionalidad existente"
    expected_behavior: "mantener un fallback explícito o marcar la capacidad como no soportada; no romper el flujo silenciosamente"

functional_requirements:
  - id: "FR-0912-01"
    requirement: "la vista principal de `source` debe renderizar el PDF mediante una integración de Zotero Reader"
    priority: "MUST"
    story_refs: ["US-0912-01"]

  - id: "FR-0912-02"
    requirement: "el sistema debe definir un adapter estable entre la app y el reader para abrir documento, página, annotation_id y anchor_text"
    priority: "MUST"
    story_refs: ["US-0912-01", "US-0912-02", "US-0912-04"]

  - id: "FR-0912-03"
    requirement: "la búsqueda existente debe seguir resolviéndose en backend y abrir el reader en contexto"
    priority: "MUST"
    story_refs: ["US-0912-02", "US-0912-05"]

  - id: "FR-0912-04"
    requirement: "los highlights existentes del producto deben seguir entregándose desde backend y verse en la nueva vista"
    priority: "MUST"
    story_refs: ["US-0912-03", "US-0912-05"]

  - id: "FR-0912-05"
    requirement: "el outline existente debe seguir abriendo el documento y navegando desde la nueva capa de reader"
    priority: "MUST"
    story_refs: ["US-0912-04"]

  - id: "FR-0912-06"
    requirement: "la integración debe soportar documentos individuales y documentos abiertos desde una carpeta Zotero"
    priority: "MUST"
    story_refs: ["US-0912-01", "US-0912-04"]

  - id: "FR-0912-07"
    requirement: "la aplicación no debe depender de texto parseado como contenido principal para lectura normal"
    priority: "MUST"
    story_refs: ["US-0912-01"]

  - id: "FR-0912-08"
    requirement: "el backend debe entregar un contrato de reader explícito y no forzar al frontend a reconstruir lógica de negocio"
    priority: "MUST"
    story_refs: ["US-0912-05"]

  - id: "FR-0912-09"
    requirement: "si existe una capacidad del reader que no cubre el flujo actual, el sistema debe definir fallback o limitación explícita antes de retirar la vista antigua"
    priority: "SHOULD"
    story_refs: ["US-0912-01", "US-0912-03", "US-0912-04"]

non_functional_requirements:
  - id: "NFR-0912-01"
    requirement: "la integración del reader no debe degradar perceptiblemente la apertura de un documento ya disponible en local o cacheado"
    priority: "SHOULD"

  - id: "NFR-0912-02"
    requirement: "la responsabilidad de búsqueda, outline, metadata y highlights debe permanecer en backend"
    priority: "MUST"

  - id: "NFR-0912-03"
    requirement: "la migración debe permitir una etapa de convivencia temporal con fallback mientras se cierran gaps funcionales"
    priority: "SHOULD"

  - id: "NFR-0912-04"
    requirement: "la integración debe respetar las obligaciones de licencia de Zotero Reader y de sus dependencias"
    priority: "MUST"

success_criteria:
  - id: "SC-0912-01"
    metric: "calidad de lectura"
    target: "la experiencia principal de lectura usa el PDF real y elimina la necesidad de leer bloques parseados como contenido principal"
    measurement: "validación manual en documentos abiertos desde source"

  - id: "SC-0912-02"
    metric: "continuidad funcional"
    target: "búsqueda, highlights y outline siguen operativos tras la migración del visor"
    measurement: "smoke manual de los tres flujos sobre documentos reales"

  - id: "SC-0912-03"
    metric: "contrato backend"
    target: "el frontend no reconstruye negocio de búsqueda o anotaciones para alimentar el reader"
    measurement: "revisión de contratos y ownership durante la implementación"

  - id: "SC-0912-04"
    metric: "navegación contextual"
    target: "los resultados de búsqueda y outline aterrizan en el documento correcto y con el mejor contexto disponible"
    measurement: "pruebas manuales con pdf_hash/page/anchor/annotation"

open_questions:
  - Q: "¿El primer corte debe soportar solo lectura + highlights existentes, o también creación/edición de anotaciones dentro del reader?"
    A: ""
  - Q: "¿La migración inicial cubrirá solo PDFs o también EPUB/HTML si el reader lo soporta?"
    A: ""
  - Q: "¿Se mantendrá una vista fallback basada en texto parseado durante la transición o el reemplazo debe ser total desde el primer release?"
    A: ""
  - Q: "¿Queremos un contrato backend nuevo específico para el reader o reusar endpoints existentes y añadir un adapter fino?"
    A: ""
  - Q: "NEEDS CLARIFICATION: ¿Qué alcance de apertura de código estáis dispuestos a asumir si el producto integra directamente Zotero Reader bajo AGPL?"
    A: ""

notes:
  - "Zotero Reader es open source y está publicado como `zotero/reader`; Zotero documenta su código bajo AGPLv3 salvo indicación en sentido contrario."
  - "La migración debe tratarse como sustitución del visor, no como sustitución del backend de búsqueda o de anotaciones."
  - "El parser actual sigue siendo útil para indexado, búsqueda, outline y support contracts, pero deja de ser la fuente de lectura principal."
  - "Esta migración introduce una decisión de licencia/arquitectura que debe permanecer visible durante stories y tasks."
```
