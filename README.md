# Key Terms Slides (shadcn)

SPA en React + TypeScript (Vite + Tailwind/shadcn) que importa CSV/Excel (todas las hojas), filtra filas con columna `Color` = `término clave` y genera una slide por texto. Si no existe la columna `Color`, usa el header `Key Terms catalogados` (o `Key Terms`) como fallback.

## Cómo correr (SPA)
- `npm install`
- `npm run dev`
- Abrir `http://localhost:5173`

> Todo el parseo es client-side (PapaParse para CSV, xlsx para Excel). No hay backend.

## Backend opcional (PDFs → términos desde subrayados verdes)
- `python3 -m venv .venv && source .venv/bin/activate`
- `pip install -r requirements.txt`
- `python3 -m uvicorn app:app --reload`
- Endpoint: `POST /api/analyze-colors` (multipart, máx 10 PDFs, máx 25 MB c/u). Ejecuta `scripts/extraer_subrayados.py`, lee `resumen_highlights.xlsx` y devuelve colores detectados (columna `Color`): `{"colors":[{"hex":"#00FF00","rgb":[0,255,0],"count":12,"defaultName":"Término clave"}],"meta":{"filesProcessed":n,"annotationsScanned":m}}`
- Endpoint: `POST /api/process-pdfs` (multipart, máx 10 PDFs, máx 25 MB c/u). Ejecuta `scripts/extraer_subrayados.py` sobre los PDFs, lee el Excel generado (`resumen_highlights.xlsx`) y devuelve los textos con color “Término clave”. Respuesta: `{"terms":[...],"count":n,"files_processed":m,"message":...}`
- Frontend llama a `VITE_API_BASE` (por defecto `http://localhost:8000`). Si cambias el puerto, exporta `VITE_API_BASE` antes de `npm run dev`.
- Ejemplo curl:
  ```bash
  # Detectar colores
  curl -X POST http://localhost:8000/api/analyze-colors \
    -F "files=@/ruta/a/archivo.pdf" \
    -H "Accept: application/json"

  # Extraer términos “Término clave”
  curl -X POST http://localhost:8000/api/process-pdfs \
    -F "files=@/ruta/a/archivo.pdf" \
    -H "Accept: application/json"
  ```

## Estructura nueva
- `index.html`: entry Vite.
- `src/App.tsx`: flujo principal.
- `src/lib/parseFile.ts`: parsing de todas las hojas + filtro por `Color = término clave` (fallback a `Key Terms`).
- `src/components/FileImportBar.tsx`: selector de archivo + botón Importar.
- `src/components/PdfUploadBar.tsx`: selector múltiple de PDFs (máx 10) con validación y estado local.
- `src/components/SlidesBoard.tsx`, `src/components/SlideCard.tsx`: UI de slides + drag & drop + edición/borrado.
- `src/components/ui/*`: primitivos shadcn (button, badge, card, etc.).

## Slice PDFs (UI)
- Selecciona hasta 10 PDFs (solo PDF, validación en UI).
- Muestra nombres seleccionados y deshabilita “Procesar” si hay errores o sin archivos.
- No hay backend: el botón “Procesar” solo refleja el estado local para pruebas de UX.

---

Página estática para curar slides de “key terms” extraídos desde `highlights.xlsx`. Permite reordenar, editar, eliminar y agregar slides nuevas.

## Estructura
- `public/index.html`: markup y tokens de tema (shadcn + Tailwind CDN).
- `src/styles.css`: variables de color/radio y fondo.
- `src/main.js`: lógica de UI (preview, drag & drop, edición, alta/baja).
- `src/data/keyTerms.js`: seed inicial de términos (columna “Término clave” de `highlights.xlsx`).

## Cómo correr
- Opción rápida: abrir `public/index.html` en el navegador (usa los assets ya copiados en `public/`).
- Con servidor: `cd highlights && python3 -m http.server 8000` y abrir `http://localhost:8000/public/`.

## Subir CSV/Excel
- Botón “Subir CSV/XLSX” (ícono de Excel) permite cargar un archivo local (`.csv`, `.xlsx`, `.xls`).
- Busca la columna que contenga “key” en el header; si no existe, toma la primera columna.
- Reemplaza la lista de slides con los términos cargados.

## Actualizar “key terms”
- Edita `src/data/keyTerms.js` con la lista deseada.
- Si regeneras `highlights.xlsx` (vía `scripts/extraer_subrayados.py`), copia la nueva lista en ese archivo de datos.

## Colaboración
- Mantén IDs en `index.html` (ej. `slide-list`, `preview-term`) para que `main.js` siga enlazando.
- Evita lógica inline en HTML; añade utilidades en `src/` y referencias desde `public/index.html` con `type="module"`.
