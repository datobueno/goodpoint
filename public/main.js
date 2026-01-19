import { keyTerms as seedKeyTerms } from "./data/keyTerms.js";

const state = {
  slides: seedKeyTerms.map((term, idx) => ({ id: idx + 1, term: (term || "").trim() })),
  activeId: null,
  draggingId: null,
};

const elements = {};

const selectors = [
  "slide-list",
  "preview-term",
  "preview-index",
  "preview-sub",
  "slide-count",
  "add-form",
  "new-term",
  "prev-btn",
  "next-btn",
  "upload-input",
  "upload-btn",
  "file-name",
  "upload-status",
  "select-btn",
];

const setStatus = (text) => {
  if (elements["upload-status"]) elements["upload-status"].textContent = text;
};

const setLoading = (isLoading) => {
  const btnSpinner = document.getElementById("upload-spinner");
  const btnText = document.getElementById("upload-btn-text");
  const inlineSpinner = document.getElementById("upload-inline-spinner");
  const uploadBtn = elements["upload-btn"];
  const selectBtn = elements["select-btn"];
  
  if (btnSpinner) {
    btnSpinner.classList.toggle("hidden", !isLoading);
  }
  if (btnText) {
    btnText.textContent = isLoading ? "Importando..." : "Importar";
  }
  if (inlineSpinner) {
    inlineSpinner.classList.toggle("hidden", !isLoading);
  }
  if (uploadBtn) {
    uploadBtn.disabled = isLoading;
    if (isLoading) {
      uploadBtn.classList.add("opacity-70", "cursor-not-allowed");
    } else {
      uploadBtn.classList.remove("opacity-70", "cursor-not-allowed");
    }
  }
  if (selectBtn) {
    if (isLoading) {
      selectBtn.classList.add("pointer-events-none", "opacity-50");
    } else {
      selectBtn.classList.remove("pointer-events-none", "opacity-50");
    }
  }
};

const setElements = () => {
  selectors.forEach((id) => {
    elements[id] = document.getElementById(id);
  });
};

const loadTerms = (terms) => {
  const cleaned = terms.map((t) => (t || "").toString().trim()).filter(Boolean);
  if (cleaned.length === 0) return;
  state.slides = cleaned.map((term, idx) => ({ id: Date.now() + idx, term }));
  state.activeId = state.slides[0].id;
  render();
  setStatus(`Slides generadas: ${state.slides.length}`);
};

const isKeyColor = (value) => {
  const norm = (value || "").toString().trim().toLowerCase();
  // Más variaciones del término "término clave"
  return [
    "término clave", 
    "termino clave", 
    "key term", 
    "key terms",
    "clave",
    "amarillo"  // Por si está marcado con color amarillo
  ].some((k) => norm.includes(k));
};

const cleanTexto = (value) => (value || "").toString().replace(/^\s*\[\d+(?:\.\d+)?\]\s*/, "").trim();

const chooseDelimiter = (line) => {
  const comma = line.split(",").length;
  const semicolon = line.split(";").length;
  const tab = line.split("\t").length;
  const max = Math.max(comma, semicolon, tab);
  if (max === semicolon) return ";";
  if (max === tab) return "\t";
  return ",";
};

const parseCSV = (text) => {
  try {
    const lines = text.split(/\r?\n/).filter((l) => l.trim() !== "");
    if (!lines.length) return [];
    
    const delimiter = chooseDelimiter(lines[0]);
    console.log("Delimitador detectado:", delimiter === "," ? "coma" : delimiter === ";" ? "punto y coma" : "tabulador");
    
    const header = lines[0].split(delimiter).map((h) => h.trim().toLowerCase());
    console.log("Header CSV:", header);
    
    const colorIdx = header.findIndex((h) => h.includes("color") || h.includes("tipo"));
    const textoIdx = header.findIndex((h) => h.includes("texto") || h.includes("text") || h.includes("contenido"));
    const keyIdx = header.findIndex((h) => h.includes("key") || h.includes("clave") || h.includes("term"));
    
    console.log("Índices CSV - Color:", colorIdx, "Texto:", textoIdx, "Key:", keyIdx);
    
    let terms = [];

    if (colorIdx >= 0 && textoIdx >= 0) {
      console.log("Usando método Color + Texto para CSV");
      terms = lines
        .slice(1)
        .map((line) => line.split(delimiter))
        .filter((cols) => {
          const isKey = isKeyColor(cols[colorIdx]);
          if (isKey) {
            console.log("Término CSV encontrado:", cols[textoIdx]);
          }
          return isKey;
        })
        .map((cols) => cleanTexto(cols[textoIdx]))
        .filter(Boolean);
    } else {
      const idx = keyIdx >= 0 ? keyIdx : 0;
      console.log("Usando columna índice:", idx);
      terms = lines
        .slice(1)
        .map((line) => line.split(delimiter)[idx])
        .filter(Boolean);
    }
    
    console.log("Términos CSV extraídos:", terms.length);
    return terms;
  } catch (error) {
    console.error("Error al parsear CSV:", error);
    return [];
  }
};

const parseExcel = (data) => {
  if (typeof XLSX === "undefined") {
    alert("No se pudo cargar la librería XLSX. Verifica tu conexión a internet.");
    return [];
  }
  
  try {
    const workbook = XLSX.read(data, { type: "array" });
    const sheet = workbook.Sheets[workbook.SheetNames[0]];
    const rows = XLSX.utils.sheet_to_json(sheet, { header: 1, defval: "" });
    
    if (!rows || rows.length === 0) {
      console.warn("El archivo Excel está vacío");
      return [];
    }
    
    // Normalizar el header
    const header = rows[0].map((h) => (h || "").toString().trim().toLowerCase());
    
    console.log("Header encontrado:", header);
    
    // Buscar columnas relevantes (más flexible)
    const colorIdx = header.findIndex((h) => 
      h.includes("color") || h.includes("colour") || h.includes("tipo")
    );
    const textoIdx = header.findIndex((h) => 
      h.includes("texto") || h.includes("text") || h.includes("contenido") || h.includes("content")
    );
    const keyIdx = header.findIndex((h) => 
      h.includes("key") || h.includes("clave") || h.includes("term")
    );

    console.log("Índices encontrados - Color:", colorIdx, "Texto:", textoIdx, "Key:", keyIdx);

    let terms = [];
    
    // Si encontramos Color y Texto, filtramos por "Término clave"
    if (colorIdx >= 0 && textoIdx >= 0) {
      console.log("Usando método Color + Texto");
      terms = rows
        .slice(1)
        .filter((r) => {
          const colorValue = r[colorIdx];
          const isKey = isKeyColor(colorValue);
          if (isKey) {
            console.log("Término clave encontrado:", r[textoIdx]);
          }
          return isKey;
        })
        .map((r) => cleanTexto(r[textoIdx] || ""))
        .filter(Boolean);
    } 
    // Si solo hay columna de términos clave, usarla directamente
    else if (keyIdx >= 0) {
      console.log("Usando método columna Key");
      terms = rows
        .slice(1)
        .map((r) => (r[keyIdx] || "").toString().trim())
        .filter(Boolean);
    }
    // Como último recurso, usar la primera columna
    else {
      console.log("Usando primera columna como fallback");
      terms = rows
        .slice(1)
        .map((r) => (r[0] || "").toString().trim())
        .filter(Boolean);
    }
    
    console.log("Términos extraídos:", terms.length);
    return terms;
  } catch (error) {
    console.error("Error al parsear Excel:", error);
    return [];
  }
};

const handleFile = (file) => {
  const ext = file.name.split(".").pop().toLowerCase();
  setStatus("Extrayendo información...");
  setLoading(true);
  
  const reader = new FileReader();
  reader.onload = (event) => {
    try {
      const result = event.target.result;
      let terms = [];
      
      if (ext === "csv") {
        setStatus("Procesando CSV...");
        terms = parseCSV(result);
      } else if (ext === "xlsx" || ext === "xls") {
        setStatus("Extrayendo términos del Excel...");
        terms = parseExcel(result);
      } else {
        alert("Formato no soportado. Usa CSV o Excel (.xlsx/.xls).");
        setStatus("Formato no soportado.");
        setLoading(false);
        return;
      }
      
      if (!terms || terms.length === 0) {
        alert("No se encontraron términos clave en el archivo. Verifica que haya una columna 'Color' con 'Término clave' y una columna 'Texto'.");
        setStatus("No se encontraron términos clave.");
        setLoading(false);
        return;
      }
      
      loadTerms(terms);
      setStatus(`✓ Importación completada: ${terms.length} término${terms.length !== 1 ? 's' : ''} clave encontrado${terms.length !== 1 ? 's' : ''}.`);
      setLoading(false);
    } catch (error) {
      console.error("Error al procesar el archivo:", error);
      alert("Error al procesar el archivo: " + error.message);
      setStatus("Error al procesar el archivo.");
      setLoading(false);
    }
  };
  
  reader.onerror = () => {
    alert("Error al leer el archivo.");
    setStatus("Error al leer el archivo.");
    setLoading(false);
  };
  
  if (ext === "csv") {
    reader.readAsText(file, "utf-8");
  } else {
    reader.readAsArrayBuffer(file);
  }
};

const setActive = (id) => {
  state.activeId = id;
  render();
};

const renderPreview = () => {
  const { previewIndex, previewSub, previewTerm } = elements;
  if (!state.activeId || state.slides.length === 0) {
    previewIndex.textContent = "—";
    previewTerm.textContent = "Sin slides";
    previewSub.textContent = "Agrega un término para empezar";
    return;
  }
  const idx = state.slides.findIndex((s) => s.id === state.activeId);
  const slide = state.slides[idx];
  previewIndex.textContent = idx + 1;
  previewTerm.textContent = slide.term || "Término sin texto";
  previewSub.textContent = "Key term · editable";
};

const makeSlideItem = (slide, index) => {
  const li = document.createElement("li");
  li.className =
    "group rounded-xl border bg-white/90 p-4 shadow-sm backdrop-blur transition hover:-translate-y-0.5 hover:shadow-md";
  li.dataset.id = slide.id;
  li.draggable = true;

  if (slide.id === state.activeId) {
    li.classList.add("border-primary/50", "shadow-lg");
  }

  const row = document.createElement("div");
  row.className = "flex items-start gap-3";

  const badge = document.createElement("div");
  badge.className =
    "mt-0.5 flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10 text-sm font-semibold text-primary";
  badge.textContent = index + 1;

  const content = document.createElement("div");
  content.className = "flex-1 space-y-2";

  const header = document.createElement("div");
  header.className = "flex items-center justify-between gap-2";

  const labelWrap = document.createElement("div");
  const label = document.createElement("p");
  label.className = "text-xs uppercase tracking-[0.2em] text-muted-foreground";
  label.textContent = "Key term";
  const title = document.createElement("p");
  title.className = "font-semibold leading-tight";
  title.textContent = slide.term || "Término sin texto";
  labelWrap.append(label, title);

  const deleteBtn = document.createElement("button");
  deleteBtn.type = "button";
  deleteBtn.dataset.delete = "true";
  deleteBtn.className =
    "rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-1.5 text-xs font-semibold text-destructive transition hover:bg-destructive hover:text-destructive-foreground";
  deleteBtn.textContent = "Eliminar";

  header.append(labelWrap, deleteBtn);

  const inputLabel = document.createElement("label");
  inputLabel.className = "text-xs text-muted-foreground";
  inputLabel.textContent = "Editar término";

  const input = document.createElement("input");
  input.type = "text";
  input.value = slide.term;
  input.dataset.edit = "true";
  input.className =
    "w-full rounded-lg border px-3 py-2 text-sm outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/30";
  input.setAttribute("aria-label", "Editar término");

  content.append(header, inputLabel, input);

  const handle = document.createElement("button");
  handle.type = "button";
  handle.dataset.handle = "true";
  handle.className =
    "mt-1 flex h-10 w-10 items-center justify-center rounded-lg border text-muted-foreground transition hover:bg-muted";
  handle.title = "Arrastra para reordenar";
  handle.setAttribute("aria-label", "Reordenar");
  handle.textContent = "⇅";

  row.append(badge, content, handle);
  li.append(row);

  li.addEventListener("click", (event) => {
    if (event.target.closest("[data-delete]") || event.target.closest("[data-edit]")) return;
    setActive(slide.id);
  });

  deleteBtn.addEventListener("click", () => {
    state.slides = state.slides.filter((s) => s.id !== slide.id);
    if (state.activeId === slide.id) {
      state.activeId = state.slides[0]?.id ?? null;
    }
    render();
  });

  input.addEventListener("input", (event) => {
    const value = event.target.value;
    slide.term = value;
    title.textContent = value || "Término sin texto";
    if (slide.id === state.activeId) {
      elements.previewTerm.textContent = value || "Término sin texto";
    }
  });

  li.addEventListener("dragstart", (event) => {
    if (!event.target.closest("[data-handle]")) {
      event.preventDefault();
      return;
    }
    state.draggingId = slide.id;
    li.classList.add("slide-ghost");
    event.dataTransfer.effectAllowed = "move";
  });

  li.addEventListener("dragend", () => {
    state.draggingId = null;
    li.classList.remove("slide-ghost");
    document.querySelectorAll(".drop-target").forEach((el) => el.classList.remove("drop-target"));
  });

  li.addEventListener("dragover", (event) => {
    if (!state.draggingId || state.draggingId === slide.id) return;
    event.preventDefault();
    li.classList.add("drop-target");
  });

  li.addEventListener("dragleave", () => {
    li.classList.remove("drop-target");
  });

  li.addEventListener("drop", (event) => {
    event.preventDefault();
    li.classList.remove("drop-target");
    if (!state.draggingId || state.draggingId === slide.id) return;
    const fromIndex = state.slides.findIndex((s) => s.id === state.draggingId);
    const toIndex = state.slides.findIndex((s) => s.id === slide.id);
    if (fromIndex === -1 || toIndex === -1) return;
    const [moved] = state.slides.splice(fromIndex, 1);
    state.slides.splice(toIndex, 0, moved);
    render();
  });

  return li;
};

const renderList = () => {
  const { slideList, slideCount } = elements;
  slideList.innerHTML = "";
  state.slides.forEach((slide, idx) => {
    const item = makeSlideItem(slide, idx);
    slideList.appendChild(item);
  });
  slideCount.textContent = `${state.slides.length} ${state.slides.length === 1 ? "slide" : "slides"}`;
};

const render = () => {
  if (state.slides.length === 0) {
    state.activeId = null;
  } else if (!state.slides.find((s) => s.id === state.activeId)) {
    state.activeId = state.slides[0].id;
  }
  renderList();
  renderPreview();
};

const bindActions = () => {
  const { addForm, newTerm, prevBtn, nextBtn, uploadInput, uploadBtn, fileName, selectBtn } = elements;
  let selectedFile = null;

  if (selectBtn && uploadInput) {
    selectBtn.addEventListener("click", () => {
      uploadInput.value = "";
    });
  }

  addForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const value = newTerm.value.trim();
    if (!value) return;
    const newSlide = { id: Date.now(), term: value };
    state.slides.push(newSlide);
    state.activeId = newSlide.id;
    newTerm.value = "";
    render();
    newTerm.focus();
  });

  prevBtn.addEventListener("click", () => {
    if (!state.activeId || state.slides.length === 0) return;
    const idx = state.slides.findIndex((s) => s.id === state.activeId);
    const nextIdx = (idx - 1 + state.slides.length) % state.slides.length;
    state.activeId = state.slides[nextIdx].id;
    render();
    document.querySelector(`[data-id="${state.activeId}"]`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  });

  nextBtn.addEventListener("click", () => {
    if (!state.activeId || state.slides.length === 0) return;
    const idx = state.slides.findIndex((s) => s.id === state.activeId);
    const nextIdx = (idx + 1) % state.slides.length;
    state.activeId = state.slides[nextIdx].id;
    render();
    document.querySelector(`[data-id="${state.activeId}"]`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  });

  uploadInput.addEventListener("change", (event) => {
    const file = event.target.files?.[0];
    selectedFile = file ?? null;
    
    // Actualizar el nombre del archivo mostrado
    if (fileName) {
      fileName.textContent = selectedFile ? selectedFile.name : "Ningún archivo";
      fileName.title = selectedFile ? selectedFile.name : ""; // Tooltip con nombre completo
    }
    
    // Actualizar el estado
    if (selectedFile) {
      setStatus(`Archivo seleccionado: ${selectedFile.name}`);
    } else {
      setStatus("Sin archivo cargado.");
    }
  });

  uploadBtn.addEventListener("click", () => {
    if (!selectedFile) {
      alert("Por favor, selecciona un archivo CSV o Excel primero.");
      setStatus("⚠ Selecciona un archivo para continuar.");
      return;
    }
    handleFile(selectedFile);
  });
};

document.addEventListener("DOMContentLoaded", () => {
  setElements();
  state.activeId = state.slides[0]?.id ?? null;
  render();
  bindActions();
});
