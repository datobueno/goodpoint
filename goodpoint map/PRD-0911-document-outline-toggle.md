---
id: PRD-0911-document-outline-toggle
kind: PRD
source_file: 0911-prd-document-outline-toggle.yaml
tags:
  - goodpoint-map
  - prd
---

# PRD-0911-document-outline-toggle

- Hub: [[Goodpoint Map]]
- Raw copy: [_raw/specs/0911-prd-document-outline-toggle.yaml](_raw/specs/0911-prd-document-outline-toggle.yaml)
- Stories: [[STORY-0911-01]], [[STORY-0911-02]]

## Source Snapshot

```yaml
id: "PRD-0911-document-outline-toggle"
version: "1.0.0"

what:
  problem: "La vista actual de documentos está centrada en anotaciones/highlights. Cuando el usuario quiere orientarse en la estructura del PDF, no existe una forma rápida de ver un esquema legible de secciones y subsecciones. Esto dificulta entender la arquitectura del documento y, en carpeta, comparar la estructura interna de varios PDFs."
  solution: "Añadir un toggle en la vista de documento que permita alternar entre 'Anotaciones' y 'Esquema del documento'. En modo esquema, mostrar una leyenda navegable con todas las secciones detectadas del documento; en vista de carpeta, mostrar una leyenda agregada con las secciones detectadas en todos los documentos de esa carpeta."

why:
  jtbd: "Cuando abro un documento o una carpeta, quiero entender rápidamente su estructura y navegar por sus secciones principales sin leerlo entero ni depender solo de los highlights."

who:
  - persona: "Investigador / lector intensivo"
    need: "Orientarse en la estructura de un PDF para saltar a las secciones relevantes."
  - persona: "Usuario de Zotero"
    need: "Ver de un vistazo qué secciones aparecen en los documentos de una carpeta sin abrir uno por uno."

key_entities:
  - name: "Document"
    description: "PDF individual procesado por la aplicación."
    attributes: ["pdf_hash", "source", "title", "page_count", "cached_structure_status"]
    relationships: ["contiene → SectionNode", "contiene → Highlight"]

  - name: "Folder"
    description: "Colección de Zotero que agrupa documentos."
    attributes: ["collection_key", "name", "document_count"]
    relationships: ["agrupa → Document"]

  - name: "SectionNode"
    description: "Nodo del esquema detectado en el PDF."
    attributes: ["label", "level", "page", "document_pdf_hash", "parent_label?"]
    relationships: ["puede contener → SectionNode", "deriva de → PDF structure"]

  - name: "DocumentOutline"
    description: "Lista ordenada de secciones y subsecciones visibles en modo esquema."
    attributes: ["scope_type", "scope_key", "items", "source_document_count?"]
    relationships: ["deriva de → SectionNode"]

  - name: "HighlightView"
    description: "Vista actual de anotaciones del documento."
    attributes: ["highlights", "active_highlight_id", "selected_filters"]
    relationships: ["compite con → DocumentOutline"]

user_stories:
  - id: "US-0911-01"
    as_a: "lector"
    i_want: "alternar entre anotaciones y esquema del documento"
    so_that: "pueda cambiar entre lectura detallada y navegación estructural sin salir de la vista"
    priority: "P1"

  - id: "US-0911-02"
    as_a: "lector"
    i_want: "ver una leyenda con todas las secciones y subsecciones detectadas de un documento"
    so_that: "pueda entender la estructura del PDF y saltar a la parte que me interesa"
    priority: "P1"

  - id: "US-0911-03"
    as_a: "usuario de carpeta Zotero"
    i_want: "ver una leyenda agregada con las secciones de todos los documentos de la carpeta"
    so_that: "pueda comparar rápidamente qué temas cubre cada documento sin abrirlos uno por uno"
    priority: "P1"

  - id: "US-0911-04"
    as_a: "lector"
    i_want: "ver el documento/esquema cargado sin una espera larga al cambiar de modo"
    so_that: "la alternancia se sienta inmediata y útil para navegar"
    priority: "P2"

acceptance_scenarios:
  - id: "AS-0911-01"
    given: "un documento abierto con anotaciones disponibles"
    when: "el usuario activa el toggle a 'Esquema del documento'"
    then: "la vista cambia a una leyenda de secciones y subsecciones en lugar de la lista de anotaciones"
    story_ref: "US-0911-01"

  - id: "AS-0911-02"
    given: "un documento con estructura detectada"
    when: "se muestra el esquema"
    then: "se listan los nodos en orden de lectura con su relación jerárquica y página de origen"
    story_ref: "US-0911-02"

  - id: "AS-0911-03"
    given: "una carpeta de Zotero con varios documentos"
    when: "el usuario abre el modo esquema para la carpeta"
    then: "se muestra una leyenda agregada con secciones de los distintos documentos y referencia clara al documento de origen"
    story_ref: "US-0911-03"

  - id: "AS-0911-04"
    given: "el usuario cambia entre anotaciones y esquema"
    when: "usa el toggle varias veces"
    then: "la vista no pierde el contexto de navegación del documento activo"
    story_ref: "US-0911-01"

  - id: "AS-0911-05"
    given: "un PDF procesado con el parsing actual"
    when: "se intenta construir el esquema"
    then: "el sistema puede usar los bloques semánticos existentes, pero si la jerarquía no es fiable debe marcarse como estructura aproximada y no como índice exacto"
    story_ref: "US-0911-02"

edge_cases:
  - id: "EC-0911-01"
    case: "PDF sin estructura detectables"
    expected_behavior: "mostrar un estado vacío o aproximado con aviso de que no se pudieron identificar secciones fiables"

  - id: "EC-0911-02"
    case: "documento con encabezados repetidos en cada página"
    expected_behavior: "evitar duplicar títulos de sección si son artefactos de header/footer"

  - id: "EC-0911-03"
    case: "carpeta con documentos muy heterogéneos"
    expected_behavior: "mantener el origen de cada sección visible para no mezclar esquemas incompatibles"

  - id: "EC-0911-04"
    case: "PDF escaneado o con OCR pobre"
    expected_behavior: "degradar a una leyenda mínima o a no disponible, sin bloquear la vista"

functional_requirements:
  - id: "FR-0911-01"
    requirement: "añadir un toggle visible entre 'Anotaciones' y 'Esquema del documento'"
    priority: "MUST"
    story_refs: ["US-0911-01"]

  - id: "FR-0911-02"
    requirement: "mostrar un esquema navegable de secciones y subsecciones para un documento individual"
    priority: "MUST"
    story_refs: ["US-0911-02"]

  - id: "FR-0911-03"
    requirement: "permitir modo esquema agregado para carpeta, agrupando secciones por documento de origen"
    priority: "MUST"
    story_refs: ["US-0911-03"]

  - id: "FR-0911-04"
    requirement: "usar el parseo del PDF para derivar la jerarquía de secciones"
    priority: "MUST"
    story_refs: ["US-0911-02", "US-0911-03"]

  - id: "FR-0911-05"
    requirement: "persistir o reutilizar la estructura detectada para evitar recalcularla en cada cambio de vista"
    priority: "SHOULD"
    story_refs: ["US-0911-04"]

  - id: "FR-0911-06"
    requirement: "si la estructura no alcanza nivel suficiente de confianza, mostrar el esquema como aproximado y no como índice exacto"
    priority: "MUST"
    story_refs: ["US-0911-02"]

  - id: "FR-0911-07"
    requirement: "mantener visible el documento o carpeta activa al alternar la vista"
    priority: "MUST"
    story_refs: ["US-0911-01", "US-0911-04"]

non_functional_requirements:
  - id: "NFR-0911-01"
    requirement: "el cambio de modo no debe introducir una espera visible si la estructura ya está cacheada"
    priority: "SHOULD"

  - id: "NFR-0911-02"
    requirement: "la representación del esquema debe ser consistente entre documento y carpeta"
    priority: "SHOULD"

  - id: "NFR-0911-03"
    requirement: "la UI debe dejar claro cuándo el esquema es aproximado"
    priority: "MUST"

success_criteria:
  - id: "SC-0911-01"
    metric: "descubrimiento estructural"
    target: "el usuario puede identificar secciones principales sin leer el documento completo"
    measurement: "validación manual en una muestra de PDFs procesados"

  - id: "SC-0911-02"
    metric: "cobertura del esquema"
    target: "la vista de esquema muestra todas las secciones detectadas por el parser"
    measurement: "comparación entre estructura parseada y render en UI"

  - id: "SC-0911-03"
    metric: "contexto en carpeta"
    target: "cada sección agregada conserva documento de origen y página"
    measurement: "inspección de la leyenda de carpeta"

  - id: "SC-0911-04"
    metric: "percepción de velocidad"
    target: "el toggle se siente inmediato cuando la estructura está cacheada"
    measurement: "prueba manual y tiempo de respuesta percibido"

open_questions:
  - Q: "¿La leyenda de esquema debe mostrar solo títulos/subtítulos o también listas y párrafos destacados?"
    A: ""
  - Q: "En modo carpeta, ¿quieres una lista unificada por tema/sección o una agrupación estricta por documento?"
    A: ""
  - Q: "¿Debe haber navegación al clickar cada sección, o solo lectura del esquema en esta primera versión?"
    A: ""
  - Q: "¿Hay que mostrar el esquema para PDFs Zotero, PDFs subidos manualmente, o ambos?"
    A: ""
  - Q: "¿Qué nivel de confianza mínimo consideramos suficiente para etiquetar una sección como sección real?"
    A: ""

notes:
  - "El parseo actual ya genera blocks semánticos con tipos title/subtitle/paragraph/list_item en muchos PDFs, pero no produce un árbol de secciones persistente ni una jerarquía robusta en todos los documentos."
  - "Para esta funcionalidad, el PRD asume que primero habrá que reforzar la capa de parsing/normalización para convertir bloques semánticos en nodos de esquema."
  - "Si se decide usar el parseo actual sin reforzarlo, el resultado debe tratarse como aproximado."
```
