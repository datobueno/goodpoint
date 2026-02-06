# Highlights Skills - Agent Capabilities

Este directorio contiene los **skills** del proyecto siguiendo la metodología de Anthropic Agent Skills.

## Filosofía

Basado en [Anthropic's Engineering - Equipping Agents for the Real World](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills):

> **Skills are self-contained, executable capabilities that agents can use to accomplish real-world tasks.**

Cada skill debe ser:
1. ✅ **Ejecutable** - Código real, no pseudo-código
2. ✅ **Auto-contenido** - Incluye todo lo necesario
3. ✅ **Orientado a resultados** - Objetivo claro
4. ✅ **Con validación** - Cómo verificar que funcionó

## Estructura de carpetas

```
.ai/skills/
├── README.md                    # Este archivo
├── TEMPLATE.md                  # Template para crear nuevos skills
├── frontend/                    # Skills de React/TypeScript
│   ├── DRAG_DROP.md
│   ├── COLOR_PICKER.md
│   └── HIGHLIGHT_RENDERING.md
├── backend/                     # Skills de FastAPI/Python
│   ├── PDF_PROCESSING.md
│   ├── COLOR_NORMALIZATION.md
│   └── API_ENDPOINTS.md
└── workflows/                   # Flujos completos
    ├── ADD_NEW_COLOR.md
    ├── DEBUG_MISSING_COLORS.md
    └── CREATE_NEW_ENDPOINT.md
```

## Cómo usar estos skills

### Para Claude/Cursor
```
Contexto: Estoy trabajando en highlights-clean
Skill: frontend/DRAG_DROP.md
Tarea: Implementar reordenamiento en una nueva lista
```

### Para desarrollo manual
1. Lee el skill correspondiente
2. Sigue los pasos ejecutables
3. Valida el resultado con los checks
4. Si falla, consulta Troubleshooting

## Crear un nuevo skill

1. Copia `TEMPLATE.md`
2. Llena las secciones siguiendo el formato
3. Incluye código ejecutable real
4. Agrega validación y troubleshooting
5. Pruébalo antes de commitear

## Skills actuales

### Frontend
- **DRAG_DROP.md** - Implementar drag & drop en listas
- **COLOR_PICKER.md** - Integrar selector de colores
- **HIGHLIGHT_RENDERING.md** - Renderizar highlights con colores

### Backend  
- **PDF_PROCESSING.md** - Extraer highlights de PDFs
- **COLOR_NORMALIZATION.md** - Convertir nombres de colores a hex
- **API_ENDPOINTS.md** - Crear endpoints documentados con FastAPI

### Workflows
- **ADD_NEW_COLOR.md** - Agregar un nuevo color al sistema
- **DEBUG_MISSING_COLORS.md** - Solucionar highlights sin color
- **CREATE_NEW_ENDPOINT.md** - Crear endpoint con Swagger completo
