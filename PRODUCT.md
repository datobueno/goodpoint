# goodpoint

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Investigadores, estudiantes y profesionales que trabajan con bibliografías extensas. El contexto prioritario es una persona que investiga una pregunta, recupera lecturas previas y necesita reutilizar evidencias al analizar o redactar.

La proto-persona «Inés, investigadora» es un perfil hipotético pendiente de validación. Recordar una idea sin sus palabras exactas ni su procedencia, repetir búsquedas y perder continuidad entre sesiones son supuestos de trabajo documentados, no hallazgos de entrevistas. Disciplina, etapa profesional, autoridad de compra y herramientas habituales siguen pendientes de conocer.

## Product Purpose

Convertir los subrayados de PDFs en un espacio de conocimiento donde buscar, organizar y revisar fragmentos conservando el acceso a su fuente. Reducir el esfuerzo de recuperar información dispersa para transformar lecturas en ideas organizadas y evidencias comprobables en su contexto.

El foco de experimentación documentado es recuperar un fragmento seleccionado pertinente para la pregunta actual e identificar correctamente su fuente, aunque no se recuerde su formulación literal. El éxito se evalúa por el tiempo hasta la recuperación correcta, controlando intentos fallidos y atribuciones erróneas.

El árbol de oportunidades propone reducir al menos un 30 % la mediana de ese tiempo frente al método habitual, sin empeorar los controles. Es una meta para un piloto; la línea base y los resultados están pendientes de medir.

## Positioning

El enfoque propuesto combina recuperación de evidencias entre lecturas, organización alrededor de ideas y comprobación en el pasaje original, al servicio del análisis y la redacción propios.

La diferenciación competitiva sigue pendiente de demostrar. Reunir subrayados y conservar su procedencia no constituye por sí solo una ventaja exclusiva. La búsqueda por significado es la POC recomendada en el contexto; su ventaja de recuperación requiere validación.

## Operating Context

Uso en una aplicación web, en casa y durante sesiones de revisión bibliográfica, recuperación de lecturas, análisis y redacción. El usuario retoma preguntas entre sesiones y trabaja con PDFs y fragmentos seleccionados durante la lectura.

Los trabajos documentados son:

1. Recuperar evidencias relevantes entre lecturas.
2. Relacionar aportaciones de varias fuentes alrededor de una idea.
3. Comprobar si un pasaje respalda una afirmación mediante su contexto original.
4. Contrastar hallazgos antes de formular una postura.
5. Decidir qué evidencia buscar a continuación.
6. Construir un argumento propio respaldado por las lecturas.

El análisis competitivo del contexto prioriza los tres primeros. Los tres últimos expresan una dirección de producto, sin acreditar capacidades implementadas ni necesidades validadas.

## Capabilities and Constraints

### Estado observado en el repositorio

- El README describe importación de PDFs, extracción de highlights con colores, búsqueda, revisión de fuentes y organización mediante clusters y Spaces.
- El código actual incluye integración con Zotero, lectura de fuentes y búsqueda semántica. Su presencia se ha comprobado mediante inspección estática; esta inicialización no verifica su funcionamiento ni su calidad.
- La arquitectura canónica es React + TypeScript en `src/` y FastAPI en `backend/`. `app.py` y `api_models.py` son capas de compatibilidad según la documentación del proyecto.
- El modo local base está documentado sin dependencia obligatoria de servicios externos; Supabase y el descubrimiento de artículos relacionados son integraciones opcionales.

### Terminología y límites que preservar

- Un highlight es un fragmento seleccionado; otras coincidencias en el texto completo deben poder distinguirse de lo seleccionado durante la lectura.
- Fuente, fragmento y contexto original deben mantener una correspondencia comprobable.
- Un Space, una colección de Zotero y un cluster son conceptos distintos. El journey técnico del repositorio usa «colección» como escenario y Space como destino de organización, sin equipararlos.
- Los contratos de `/api/highlights` deben preservar `cluster_id`, `cluster_name` y `cluster_color`. `position_confidence` puede ser una etiqueta de texto.
- Los cambios deben ser mínimos y deterministas, reutilizar componentes y respetar los límites de `AGENTS.md`.

### Decisiones y validaciones abiertas

- Búsquedas guardadas con filtros, historial y selecciones vinculadas a preguntas aparecen como soluciones propuestas; su disponibilidad no se ha verificado aquí.
- No está confirmada la prioridad de Zotero como requisito del público objetivo, aunque existe integración en el código.
- Relacionar, contrastar y construir argumentos no implica que exista asistencia automática implementada para esos trabajos.
- Idiomas de interfaz, requisitos específicos de accesibilidad y condiciones comerciales quedan pendientes de definir.

## Brand Commitments

El nombre existente es **goodpoint**, escrito en minúsculas en el README. No se ha establecido una voz de marca adicional en el contexto consultado.

## Evidence on Hand

El usuario señaló como fuente de verdad de producto la carpeta local:

`/Users/lombi/Documents/lombi's_obsidian/Labasad/ejercicio_practico/Sesion_2/Contexto`

Documentos utilizados dentro de esa carpeta:

- `5W.md`: público, propósito, momento y entorno de uso.
- `Proto-personas/PP-01-Ines-Investigadora.md`: supuestos de usuario y límites de validación.
- `JTBD/JTBD-01/01_JTBD.md` a `JTBD/JTBD-06/06_JTBD.md`: trabajos, dolores y beneficios buscados.
- `JTBD/JTBD-01/opportunity-solution-tree.md`: oportunidades, hipótesis, POC y medición propuesta.
- `JTBD/JTBD-01/User stories/US-01.01.md`, `US-01.10.md` y `JTBD/JTBD-03/User stories/US-03.01.md`: importación, continuidad de búsqueda y retorno a la fuente.
- `competitor-analysis.md`: análisis documental fechado el 4 de noviembre de 2026; no acredita pruebas comparativas con usuarios ni ventajas exclusivas. Sus datos comerciales no se han actualizado en esta inicialización.

Evidencia del repositorio: `README.md`, `docs/ARCHITECTURE.md`, `package.json`, `src/App.tsx` y `specs/journey-guardar-highlight-coleccion.md`. La lectura de código y el journey técnico son evidencia estática, no pruebas funcionales.

Los materiales consultados no aportan testimonios de participantes, resultados del piloto ni métricas de mejora observada. No fabricar estas pruebas ni presentar hipótesis como resultados.

## Product Principles

1. Conservar la procedencia de cada fragmento y facilitar la comprobación en su contexto original.
2. Ayudar a recuperar aportaciones pertinentes para una pregunta, incluso cuando no se recuerda la formulación literal; validar la eficacia del mecanismo.
3. Favorecer la continuidad entre sesiones y la reutilización de lecturas sin mantenimiento desproporcionado.
4. Mantener el control de la persona sobre fuentes, interpretaciones y argumentos; permitir revisar límites, objeciones y evidencia discordante.
5. Distinguir subrayados, coincidencias, interpretaciones e hipótesis; una referencia o una respuesta de IA no sustituye la comprobación del respaldo.
