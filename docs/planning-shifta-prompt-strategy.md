# Prompt-strategy for interaction design

Planning docente · 5 semanas · modalidad online · versión de trabajo de 13 de septiembre de 2026.

## A. METODOLOGÍA EXTRAÍDA DEL REPOSITORIO

La metodología encontrada consiste en **externalizar las decisiones de diseño, convertirlas en unidades de trabajo delimitadas y contrastar sus resultados con criterios persistentes**. El repositorio contiene mecanismos concretos para hacerlo, pero también discontinuidades entre documentación, especificaciones, código y versionado. No acredita un proceso completamente autónomo ni una trazabilidad uniforme.

**Alcance del análisis.** Se inventariaron las áreas propias de código, documentación, instrucciones, skills, configuración, scripts y pruebas; se analizaron 126 especificaciones de primer nivel —74 JSON y 52 YAML—, cadenas relacionadas, el mapa documental y los diez commits del historial accesible. Se revisaron mecanismos de implementación y validación mediante código, sin ejecutar la aplicación ni sus pruebas. Referencia del checkout: `4aa60a1`, con cambios locales preexistentes. Se excluyeron secretos, dependencias, bundles de terceros y datos de usuario; los artefactos generados se estudiaron a través de sus productores y documentación.

**Fuentes docentes verificadas.** El contenido de [AI Prompt Strategy for digital products](https://docs.google.com/document/d/1otlkk630QTOuMI8WL9jRQv_S6U04Oxug_QQjj8vqsWk/edit) determina objetivos y alcance; [Agentic design for interactive interfaces - Shifta](https://docs.google.com/document/d/1MfT-2tIWXcs3DKhiXDrmmzpUsoAqGtOR4pzfA3M1Q_Y/edit) aporta la progresión pedagógica; [Plantilla Planning SHIFTA](https://docs.google.com/presentation/d/1bMmxAuWnlG240iJcL8kiDDH-ZPWd-Xlm/edit) fija la organización semanal. Se consultó además [Plantilla Plan docente Curso.docx](https://docs.google.com/document/d/1DxJAQ-zEIUqC8QYyERNomr1921u-NBim/edit), localizada en la misma carpeta, como referencia complementaria cuya aplicación académica debe confirmarse.

Los enlaces inicialmente rotulados no coincidían con sus contenidos: el primero abría `guion_codefest_final`; el segundo, el documento de Prompt Strategy. Se localizaron los documentos correctos por título y contenido. El guion ajeno al curso no se utilizó como fuente curricular.

### Secuencias observadas

**EVIDENCIA DIRECTA DEL REPOSITORIO:** coexisten varias rutas:

- En JSON: **PRD → slice de planificación → solicitud de implementación**. Los artefactos distinguen explícitamente `plan` de `implement` y limitan archivos, tareas y comprobaciones. Ejemplo: [slice de planificación](/Users/lombi/Documents/highlights-clean/specs/SLC-FE-0904-highlight-source-review.json:2) y [solicitud de implementación](/Users/lombi/Documents/highlights-clean/specs/IMP-FE-0904-02.json:2).
- En YAML: **PRD → STORY → TASK**, con requisitos, escenarios, referencias, dependencias y responsabilidad. Ejemplo: [PRD](/Users/lombi/Documents/highlights-clean/specs/PRD-0910-source-metadata.yaml:120), [STORY](/Users/lombi/Documents/highlights-clean/specs/0910-01-story-source-canonical-metadata.yaml:30) y [TASK](/Users/lombi/Documents/highlights-clean/specs/0910-01-task-be-source-metadata-extraction.yaml:1).
- Desde diseño: **ingestión Figma → STORY → tareas de interacción**, con una excepción explícita que prescinde del PRD. Su existencia impide presentar la ruta anterior como universal: [decisión de planificación](/Users/lombi/Documents/highlights-clean/specs/0913-02-story-figma-floating-source-reader.yaml:7).
- Desde una incidencia: **reproducción → esperado/observado → evidencia del fallo**, documentado en un [artefacto de depuración](/Users/lombi/Documents/highlights-clean/specs/BR-2026-highlights-search-cmdk-cors.json:2). El diagnóstico, la corrección y su validación posterior se proponen como pasos de trabajo, pero ese archivo no demuestra que ya hayan ocurrido.

El historial aporta ejecución incremental real: los commits `2712efc`, `4d4fef3`, `7451123` y `a315f66` enlazan identificadores de implementación con incrementos sucesivos y un ajuste visual final. No prueban quién aprobó los cambios ni que todos los controles se superaran.

**INFERENCIA RAZONABLE:** el patrón común es **hacer explícita la intención → reducir ambigüedad → delimitar una intervención → ejecutarla → contrastarla → conservar lo aprendido**. Es una reconstrucción del conjunto de evidencias, no un pipeline automatizado encontrado literalmente en el código.

### Mecanismos y reparto humano–agente

En cada mecanismo se distingue la presencia del artefacto de la ejecución o aprobación efectiva del proceso.

**1. Arquitectura de contexto persistente.**

- **Qué y para qué:** se separan reglas del proyecto, recursos consultables y encargos puntuales para evitar reconstruir el contexto en cada conversación.
- **Necesita → produce:** mapa del proyecto, convenciones, límites y capacidades → instrucciones persistentes e índice de referencias.
- **Humano / agente:** el humano fija prioridades y permisos; el agente localiza y aplica información pertinente y puede proponer actualizaciones.
- **Validación / conservación:** comprobar vigencia y ausencia de contradicciones; guardar reglas y referencias en archivos accesibles al siguiente agente.
- **EVIDENCIA DIRECTA:** [AGENTS.md](/Users/lombi/Documents/highlights-clean/AGENTS.md:39) reúne ese contexto; el [ejemplo de prompt](/Users/lombi/Documents/highlights-clean/.ai/skills/README.md:37) separa contexto, skill y tarea. Es un procedimiento documentado, no un registro completo de conversaciones.

**2. Especificación y resolución de ambigüedad.**

- **Qué y para qué:** una intención se transforma en destinatario, alcance, requisitos, escenarios y casos límite; las decisiones dejan de depender de interpretaciones implícitas.
- **Necesita → produce:** problema, referencias y preguntas → especificación con respuestas, criterios observables y cuestiones abiertas.
- **Humano / agente:** el humano decide el comportamiento deseado y los límites; el agente estructura, detecta contradicciones y propone escenarios.
- **Validación / conservación:** revisar significado, sintaxis y referencias; persistir respuestas junto al requisito afectado.
- **EVIDENCIA DIRECTA:** [escenarios y requisitos](/Users/lombi/Documents/highlights-clean/specs/PRD-0910-source-metadata.yaml:120) y [preguntas respondidas](/Users/lombi/Documents/highlights-clean/specs/SLC-FE-0904-highlight-source-review.json:80). Una frase del agente que dice «validado» no acredita aprobación humana independiente.

**3. Delegación por responsabilidad y dependencias.**

- **Qué y para qué:** se divide el trabajo por una razón principal de cambio y se diferencia planificar de modificar el sistema.
- **Necesita → produce:** especificación, dependencias y límites → tareas con entradas, salidas, archivos, invariantes y definición de terminado.
- **Humano / agente:** el humano autoriza alcance y excepciones; el agente propone descomposición y ejecuta la unidad autorizada.
- **Validación / conservación:** comprobar que cada tarea responde a un resultado de uso y que sus dependencias existen; conservar identificadores y enlaces.
- **EVIDENCIA DIRECTA:** [ownership y verificación](/Users/lombi/Documents/highlights-clean/specs/0910-01-task-be-source-metadata-extraction.yaml:34). Los roles de [AGENTS.md](/Users/lombi/Documents/highlights-clean/AGENTS.md:172) son responsabilidades declaradas, no prueba de que se hayan ejecutado múltiples agentes simultáneos.

**4. Skills y selección del contexto necesario.**

- **Qué y para qué:** un procedimiento recurrente se empaqueta con activación, pasos, límites y validaciones; las referencias amplían el contexto cuando se necesitan.
- **Necesita → produce:** tarea repetible, reglas y ejemplos → instrucciones reutilizables y un resultado delimitado por invocación.
- **Humano / agente:** el humano decide el estándar y sus excepciones; el agente aplica el procedimiento y propone mejoras cuando falla.
- **Validación / conservación:** comprobar uso sobre más de un caso y actualizar la instrucción que originó el error; persistir skill y referencias.
- **EVIDENCIA DIRECTA:** [skill adaptada al proyecto](/Users/lombi/Documents/highlights-clean/.agents/skills/strict-shadcn/SKILL.md:15) y [referencias progresivas](/Users/lombi/Documents/highlights-clean/.agents/skills/vercel-react-best-practices/SKILL.md:107). Parte de las skills depende de enlaces a una instalación personal externa. El catálogo de `.ai/skills/README.md` no está materializado en esa carpeta.

**5. Traducción de diseño a contexto implementable.**

- **Qué y para qué:** una referencia visual identificable se acompaña de estructura, componentes, restricciones y comportamiento para orientar una implementación coherente.
- **Necesita → produce:** nodo de Figma, datos de diseño y convenciones locales → contexto de ingestión, correspondencias y propuesta de implementación.
- **Humano / agente:** el humano resuelve ambigüedades y desviaciones; el agente recupera contexto, reutiliza componentes y propone la traducción.
- **Validación / conservación:** comparar diseño, estados y resultado; registrar referencia y justificación de diferencias.
- **EVIDENCIA DIRECTA:** [procedimiento Figma](/Users/lombi/Documents/highlights-clean/.agents/skills/implement-design/SKILL.md:54), configuración de servidor en `.mcp.json` y [assets referenciados en código](/Users/lombi/Documents/highlights-clean/src/components/HighlightCluster.tsx:27). No se ha demostrado conectividad actual, mappings de Code Connect publicados ni sincronización bidireccional automática.

**6. Validación en capas.**

- **Qué y para qué:** se combinan comprobaciones estructurales, técnicas, de contrato y de comportamiento; cada una responde a una pregunta diferente.
- **Necesita → produce:** criterios, casos, versión del sistema y resultados esperados → evidencia de ejecución, diferencias e informe.
- **Humano / agente:** el humano define qué resultado es aceptable y decide su aceptación; el agente ejecuta comprobaciones y prepara comparaciones.
- **Validación / conservación:** distinguir prueba disponible, prueba ejecutada, evidencia suficiente y aprobación; conservar resultados vinculados a la versión y al criterio.
- **EVIDENCIA DIRECTA:** [CI](/Users/lombi/Documents/highlights-clean/.github/workflows/ci.yml:27), [pruebas de contrato locales](/Users/lombi/Documents/highlights-clean/tests/api/test_contracts.py:25), [comparación visual en Storybook](/Users/lombi/Documents/highlights-clean/src/stories/HighlightCard.stories.tsx:64) e [informes con versiones](/Users/lombi/Documents/highlights-clean/backend/services/semantic_evaluation_service.py:185). Su presencia no demuestra controles superados.

**7. Corrección y conservación de decisiones.**

- **Qué y para qué:** las desviaciones se describen mediante esperado/observado y se corrige tanto el resultado como la información que condicionará la siguiente iteración.
- **Necesita → produce:** evidencia del fallo, decisión vigente y dependencias → ajuste acotado, decisión actualizada y nuevas comprobaciones.
- **Humano / agente:** el humano decide si debe cambiar la intención o la implementación; el agente localiza artefactos afectados y propone una corrección trazable.
- **Validación / conservación:** repetir el caso fallido y los criterios que deben seguir cumpliéndose; conservar relaciones entre requisito, tarea, cambio y resultado.
- **EVIDENCIA DIRECTA:** [decisiones de alcance conservadas](/Users/lombi/Documents/highlights-clean/specs/PRD-0913-semantic-search.yaml:23), commits con IDs y [plantilla de revisión](/Users/lombi/Documents/highlights-clean/.github/pull_request_template.md:1). No se encontró un registro central de decisiones con aprobaciones completas.

### Límites que forman parte del aprendizaje

**EVIDENCIA DIRECTA DEL REPOSITORIO:** ocho JSON del conjunto inspeccionado no pudieron parsearse y aparecen cinco identificadores duplicados. Por ejemplo, [dos tareas comparten identidad](/Users/lombi/Documents/highlights-clean/specs/0911-02-task-be-document-outline-delivery.yaml:1). También existen referencias sin destino, documentación antigua y discrepancias entre decisiones persistidas y UI actual.

Además, [`.gitignore`](/Users/lombi/Documents/highlights-clean/.gitignore:31) excluye `test_*.py` y, desde su bloque de archivos internos, specs e instrucciones. La suite principal está disponible localmente pero no en el checkout versionado. **Persistencia local no equivale a reproducibilidad compartida.**

**PROPUESTA PEDAGÓGICA:** aprovechar estas discontinuidades para enseñar a validar el propio sistema de información. No reproducir sus defectos ni atribuirle controles que no tiene.

## B. PRINCIPIOS REUTILIZABLES

1. **Diseñar la información antes de delegar.** El prompt operativo debe señalar un objetivo, fuentes pertinentes, restricciones, salida esperada y criterio de cierre.
2. **Separar cuatro funciones.** Instrucciones: cómo trabajar y con qué límites. Contexto: qué se sabe y de dónde procede. Especificaciones: qué debe ocurrir y cómo aceptarlo. Prompt puntual: qué intervención se solicita ahora.
3. **Elegir el formato por su función.** En el curso se propone Markdown para contexto, reglas y decisiones; YAML para especificaciones editables; JSON para datos de ejemplo, contratos e informes procesables. Es una convención didáctica, no una exclusividad técnica de cada formato.
4. **Definir comportamiento observable.** Describir disparadores, estados, errores, recuperación y condiciones de aceptación; una pantalla estática no sustituye esa información.
5. **Delegar una responsabilidad identificable.** Cada tarea necesita entradas, límites, dependencias y una evidencia de finalización.
6. **Mantener el juicio humano operativo.** Aceptar una decisión exige explicar qué criterio cumple y con qué evidencia; el agente puede preparar el registro, pero no atribuirse la aprobación humana.
7. **Corregir el origen de la desviación.** Si el problema es una regla ambigua, actualizarla antes de repetir la generación; si es ejecución incorrecta, conservar el requisito y corregir su implementación.
8. **Demostrar reutilización y continuidad.** Una skill se aplica en más de un caso; otro agente o persona puede reanudar el trabajo con los archivos compartidos y reproducir los comportamientos acordados.

Estos principios se aplican a SaaS, servicios digitales, webs, prototipos, herramientas internas y otras interfaces. No requieren conocer el producto del repositorio.

## C. DECISIONES PEDAGÓGICAS

Todo lo que sigue se identifica como **PROPUESTA PEDAGÓGICA**. Los objetivos y requisitos proceden de las fuentes docentes; la distribución temporal, los ejercicios, las rúbricas y los mínimos de entrega son decisiones propuestas para hacerlos enseñables.

### Una narrativa y un único proyecto

Cada estudiante elige un problema de interacción y mantiene el mismo sistema durante las cinco semanas. Alcance recomendado: **un recorrido principal, dos o tres vistas o estados de presentación, una entidad de datos y una conexión mínima entre interfaz y backend**. Un ejemplo opcional sería solicitar y consultar la reserva de un recurso; el contenido concreto lo decide el alumno.

La secuencia acumulativa es:

**S1: intención y contexto → S2: comportamiento especificado → S3: primer incremento funcional y delegación → S4: integración del diseño desde Figma → S5: corrección, reproducción y entrega.**

El resultado mínimo es un prototipo funcional de extremo a extremo, con datos de prueba y alcance documentado. No se exige un servicio listo para producción. La estructura inicial y el entorno se entregan preparados; el aprendizaje se centra en dirigir y validar la implementación mediante especificaciones, sin exigir programación manual previa.

Se toma del curso de Agentic Design la relación entre diagnóstico, organización del sistema, reglas de comportamiento y validación del prototipo. Se extiende esa progresión a diez sesiones; sus nombres de comandos no se presentan como herramientas ya instaladas en este curso.

### Tiempo y modalidad

**Propuesta de distribución:** diez videoconferencias de 90 minutos; dos por semana, una teórica y otra práctica. Total: **5 × 2 × 90 = 900 minutos = 15 horas**. Cada agenda de la sección D suma 90 minutos.

Los pregrabados son apoyo opcional de preparación y repaso y no contienen competencias evaluables que se omitan de las sesiones. No se añade carga obligatoria oculta: cada entrega se construye en la práctica correspondiente. Debe confirmarse académicamente si las 15 horas se computan exclusivamente como docencia síncrona.

### Correspondencia con los objetivos del documento docente

| Objetivo de AI Prompt Strategy | Aplicación en el planning | Evidencia del alumno |
|---|---|---|
| Arquitecturas formales y elección Markdown/JSON/YAML | S1 introduce funciones; S2 aplica tipos, campos y validación | Carpeta de contexto, especificación YAML y ejemplos JSON coherentes |
| Estrategia completa antes de implementar | S1 delimita intención; S2 cierra scope, requisitos, aceptación y edge cases | Especificación revisada y punto de control G2 |
| Decisiones coherentes y reducción de regresiones | Invariantes desde S2; corrección y comparación en S3–S5 | Caso fallido, cambio justificado y repetición de casos anteriores |
| Integración frontend/backend mediante specs | Contrato en S2; primer flujo conectado en S3 | Entrada, respuesta y estado de error comprobables |
| Figma mediante MCP con Claude Code o Codex | S4 recupera referencia, aplica reglas y contrasta el resultado | Nodo, contexto recuperado, implementación y diferencias resueltas |
| Operar en IDE o CLI como flujo continuo | Orientación S1; ejecución y reanudación S3–S5 | Registro de ejecución, contexto de continuidad y reproducción |
| Sistema que documenta sus decisiones | Plantilla desde S1; registro generado por el agente desde S3 | Decisión, motivo, referencias, versión y aceptación humana explícita |

### Human validation gates

Los puntos de control se integran en cada entrega: **G1**, aceptar problema, alcance y fuentes; **G2**, aceptar escenarios y contrato antes de implementar; **G3**, aceptar la tarea y comprobar el primer incremento; **G4**, resolver diferencias entre Figma, reglas y resultado; **G5**, aceptar la versión reproducida con sus limitaciones.

Para cada gate el alumno conserva: decisión propuesta, criterio afectado, evidencia, persona que revisa y estado —pendiente, aceptada o requiere cambios—. El docente evalúa la calidad de ese juicio mediante la entrega. La revisión de un compañero aporta contraste, pero no sustituye la decisión del responsable del proyecto.

### Evaluación

**PROPUESTA DE EVALUACIÓN — pendiente de validación académica.** El plan docente complementario localizado plantea **40 % ejercicios, 10 % participación y 50 % proyecto final**. Se conserva provisionalmente esa base; la distribución semanal siguiente es una propuesta, no un porcentaje oficial verificado para este curso.

| Semana | Producción semanal | Participación con evidencia | Peso total |
|---|---:|---:|---:|
| S1 | 10 % | 2 % | **12 %** |
| S2 | 10 % | 2 % | **12 %** |
| S3 | 10 % | 2 % | **12 %** |
| S4 | 10 % | 2 % | **12 %** |
| S5 | 50 % | 2 % | **52 %** |
| Total | 90 % | 10 % | **100 %** |

La participación se acredita cada semana con una revisión breve de un artefacto ajeno: criterio citado, hallazgo y mejora propuesta. Se evalúa su precisión y utilidad, no la asistencia o el número de intervenciones. Esa pieza se adjunta al trabajo semanal para mantener una entrega por semana.

Cada rúbrica usa cuatro niveles de logro más ausencia de evidencia: 0, ausente; 1, ambiguo; 2, operativo con incoherencias; 3, verificado; 4, verificable y transferible. Los criterios y pesos internos se indican en cada semana. La entrega final evalúa integración, continuidad y reproducción, no vuelve a sumar las notas parciales. La estética y la complejidad del código no son criterios principales; la fidelidad se juzga respecto a decisiones y comportamientos especificados.

### Convención de archivos del alumno

Estructura propuesta, independiente del repositorio analizado:

```text
sistema/
  README.md                 # objetivo, mapa y reanudación
  instrucciones.md          # reglas persistentes; adaptación al cliente elegido
  contexto/                 # brief, fuentes y vocabulario
  specs/                    # intención, historia, tareas y casos de aceptación
  contratos/                # entradas, respuestas y datos de prueba JSON
  skills/                   # procedimientos reutilizables, adaptados al cliente
  diseno/                   # referencias Figma y contexto de ingestión
  prototipo/                # implementación y configuración reproducible
  evidencias/               # ejecuciones, revisiones y reproducción
  decisiones.md             # decisiones y estados de validación humana
```

El nombre y ubicación que cada cliente requiera para cargar instrucciones o skills se explican en el material del entorno elegido. No se presupone que todos los clientes descubran automáticamente esta estructura. El paquete compartido debe incluir lo necesario para reanudar el trabajo; las referencias externas deben ser accesibles y estar identificadas.

## D. PLANNING SHIFTA FINAL

Planning: **Prompt-strategy for interaction design**.

Este planning está sujeto a posibles cambios por motivos académicos y de estructura de los contenidos. Fechas y horas sin fuente explícita: **[PENDIENTE DE CONFIRMACIÓN]**.

### S1 — De la intención a una arquitectura de información

Subtema:
Fundamentals of prompt systems: objetivo, contexto, instrucciones, especificaciones y prompt operativo. Diferencias entre una petición libre y un sistema que conserva decisiones.

Subtema:
Organización de archivos y fuentes; Markdown para contexto legible; introducción funcional a JSON y YAML. Primer mapa de responsabilidades humanas y del agente.

Trabajo evaluable:
**T1. Dossier de intención y contexto operativo.**

Producción individual: carpeta inicial del mismo proyecto que continuará todo el curso, con brief, destinatario, problema, resultado deseado, alcance y exclusiones; inventario de fuentes; instrucciones persistentes; prompt de inicio que referencia esos archivos; y primera decisión registrada. Añadir un pequeño ejemplo de datos JSON y un esquema YAML para justificar la función de cada formato. Competencia: convertir una intención de diseño en información organizada y reducir supuestos implícitos. Evidencia observable: otro lector puede identificar qué debe hacer el sistema, qué información falta y qué decisiones conserva el humano.

Evaluación:
Revisión docente del dossier con rúbrica: organización y pertinencia de la información, 40 %; claridad de objetivo y límites, 30 %; separación entre instrucciones, contexto y encargo, 30 %. El alumno justifica G1 y adjunta una revisión breve del dossier de un compañero. La gramática estructurada se profundiza en S2.

**12 % de la nota final: 10 % dossier + 2 % revisión crítica.**

Videoconferencia — [PENDIENTE DE CONFIRMACIÓN]
Sesión teórica:
**El prompt como arquitectura de información — 90 minutos.** 20 min: comparar una petición libre y una estructurada y localizar supuestos; 25 min: distinguir instrucciones, contexto, especificación y tarea puntual; 30 min: construir un prompt con objetivo, rol, restricciones, ejemplo operativo y salida esperada, introduciendo la planificación desde el resultado y el metaprompt como ayuda para revisar la estructura; 15 min: mostrar el mapa de archivos y reconocer IDE, CLI y herramientas conectadas. Herramientas: agente elegido y editor. Valor: orientar el trabajo y hacer visibles las decisiones. Relación con T1: proporciona los criterios para redactar el dossier y el prompt de inicio.

Videoconferencia — [PENDIENTE DE CONFIRMACIÓN]
Sesión práctica:
**Construir el contexto del proyecto — 90 minutos.** 10 min: delimitar un único flujo; 40 min: crear brief, fuentes, reglas y mapa de archivos con las plantillas; 20 min: pedir al agente que interprete el encargo y señale incertidumbres, contrastándolo con la intención propia; 20 min: revisión cruzada, corrección y G1. Herramientas: editor y Claude Code o Codex en el entorno preparado. Artefacto esperado: dossier T1, prompt referenciado y decisión de alcance aceptada. Valor: comprobar que el sistema entiende la intención antes de producir una solución.

### S2 — De la estrategia a una especificación verificable

Subtema:
Strategy as specification: 5W y jobs to be done; problema, objetivo, scope, requisitos, historias y criterios de aceptación. Descomposición por responsabilidad y dependencias.

Subtema:
System grammar e interacción: tipos de datos, campos obligatorios y opcionales, estados, disparadores, invariantes, errores y recuperación. YAML para la especificación y JSON para entradas y respuestas.

Trabajo evaluable:
**T2. Contrato de interacción y plan de ejecución.**

A partir de T1, producir una especificación de alcance reducido con una historia de uso, al menos tres escenarios Given/When/Then, dos casos límite pertinentes, mapa de estados y un contrato de entrada/respuesta entre interfaz y backend. Descomponer el primer incremento en tareas con referencias, dependencias y criterio de terminado. Mantener preguntas sin resolver junto al requisito afectado. Competencia: transformar estrategia y comportamiento en instrucciones implementables y comprobables. Evidencia observable: cada escenario permite decidir si el resultado cumple o falla sin inventar el comportamiento esperado.

Evaluación:
Revisión docente de la especificación y recorrido manual de escenarios: precisión de comportamiento y aceptación, 40 %; coherencia de estados y contrato, 30 %; sintaxis, referencias y ausencia de contradicciones, 30 %. El alumno demuestra una validación estructural y justifica G2 antes de autorizar implementación. Adjunta revisión crítica de un escenario de un compañero.

**12 % de la nota final: 10 % especificación + 2 % revisión crítica.**

Videoconferencia — [PENDIENTE DE CONFIRMACIÓN]
Sesión teórica:
**Especificar para poder aceptar o rechazar — 90 minutos.** 20 min: pasar de intención a requisitos y distinguir problema, solución y ejecución; 25 min: modelar estados y redactar escenarios con errores recuperables; 25 min: tipos, campos, ejemplos JSON/YAML y diferencia entre sintaxis válida y significado correcto; 20 min: descomponer tareas por responsabilidad y diseñar G2. Herramientas: editor, plantillas y validador estructural del entorno docente. Valor: reducir las decisiones que el agente tendría que adivinar. Relación con T2: produce la estructura de la especificación y del contrato que se ejecutará en S3.

Videoconferencia — [PENDIENTE DE CONFIRMACIÓN]
Sesión práctica:
**Cerrar el comportamiento antes de delegarlo — 90 minutos.** 10 min: recuperar T1 y comprobar su alcance; 40 min: escribir historia, estados, escenarios, contrato y tareas; 20 min: pedir al agente una revisión de ambigüedades y comprobar sintaxis, IDs y referencias con los recursos preparados; 20 min: revisión entre pares, corrección y G2. Artefacto esperado: T2 coherente y autorizado, con cuestiones pendientes visibles. Herramientas: editor, agente y verificaciones preparadas. Valor: obtener una base de aceptación que no dependa del aspecto de la primera generación.

### S3 — Delegación controlada y primer incremento funcional

Subtema:
The agentic loop: planificar, actuar, observar, validar y corregir. Ejecución en IDE/CLI, límites de actuación y coordinación por responsabilidades.

Subtema:
Skills reutilizables y gestión de contexto: activación, entradas, pasos, condiciones de parada y salida. Registro generado por el agente, aceptación humana y reanudación desde archivos.

Trabajo evaluable:
**T3. Primer incremento y procedimiento reutilizable de revisión.**

Ejecutar el incremento autorizado en T2 sobre el starter docente: una acción de interfaz que envía datos al backend y representa su respuesta. Conservar evidencia del recorrido correcto y de un error definido. Crear una skill o instrucción reutilizable de revisión de criterios que declare cuándo se activa, qué necesita, qué produce y cuándo requiere decisión humana; aplicarla a dos casos de este incremento. Añadir plan, evidencia de ejecución, decisión humana y nota de continuidad redactada por el agente y revisada por el alumno. Competencia: dirigir una implementación mediante especificaciones y mantener control sobre el ciclo de ejecución.

Evaluación:
Demostración acotada y revisión docente de archivos: loop y control humano, 30 %; correspondencia del flujo frontend/backend con el contrato, 30 %; reutilización del procedimiento, 25 %; registro y continuidad, 15 %. El alumno explica una propuesta aceptada, corregida o rechazada con evidencia para G3 y adjunta revisión crítica del registro de un compañero.

**12 % de la nota final: 10 % incremento y procedimiento + 2 % revisión crítica.**

Videoconferencia — [PENDIENTE DE CONFIRMACIÓN]
Sesión teórica:
**De una tarea autorizada a una evidencia — 90 minutos.** 20 min: ubicar archivos, terminal, ejecución y salida en IDE/CLI; 25 min: recorrer un loop con una condición que exige intervención humana; 25 min: descomponer una operación repetida en skill y distinguir procedimiento, agente y herramienta, incluyendo flujos lineales y condicionales; 20 min: preparar registro automático, separar propuesta de aprobación y resumir contexto para reanudar. Herramientas: Claude Code o Codex, starter y editor/terminal. Valor: convertir la delegación en un proceso inspeccionable. Relación con T3: prepara el primer incremento y su mecanismo de revisión.

Videoconferencia — [PENDIENTE DE CONFIRMACIÓN]
Sesión práctica:
**Ejecutar y revisar el primer recorrido conectado — 90 minutos.** 10 min: cargar T2 y aceptar el plan de actuación; 30 min: delegar la modificación acotada y observar petición, respuesta y estados; 20 min: construir la skill de revisión con activación, entradas, pasos, salida y condición de parada; 20 min: aplicarla a dos casos, corregir lo necesario y registrar la decisión; 10 min: comprobar G3, reanudar desde la nota de continuidad y hacer revisión cruzada. Artefacto esperado: T3 con un flujo funcional, skill reutilizada e informe enlazado con criterios. Valor: demostrar que los archivos permiten producir y retomar trabajo real.

### S4 — Figma, reglas de diseño e implementación coherente

Subtema:
Integración Figma ↔ agente ↔ implementación mediante MCP: selección del nodo, recuperación de contexto, procedencia, alcance de las herramientas y retorno de decisiones al diseño.

Subtema:
Traducción de componentes, tokens y anotaciones a comportamiento. Reutilización de patrones, detección de diferencias y validación visual y funcional.

Trabajo evaluable:
**T4. Integración trazable de una interacción diseñada en Figma.**

Sobre el incremento T3, seleccionar en la sesión una referencia Figma docente preparada o una referencia propia ya disponible y conectarla al mismo flujo. Producir identificación del nodo, contexto recuperado mediante MCP, correspondencia entre componentes/reglas y resultado, y una implementación contrastada con la referencia. Registrar las diferencias relevantes y justificar si se corrige el diseño, la especificación o la implementación; devolver al archivo de diseño la decisión aceptada mediante la capacidad MCP verificada para el entorno docente. Reutilizar el procedimiento de S3 y repetir los casos anteriores. Competencia: traducir intención visual e interactiva sin perder trazabilidad ni comportamiento ya aceptado.

Evaluación:
Comparación docente de referencia, comportamiento y evidencia: correspondencia de componentes, estados y reglas, 40 %; justificación y resolución humana de diferencias, 30 %; continuidad de criterios y ausencia de regresiones en los casos definidos, 30 %. Se acredita G4 mediante evidencia visual y funcional, no con la afirmación del agente. Adjuntar revisión crítica de una diferencia detectada en otro proyecto.

**12 % de la nota final: 10 % integración + 2 % revisión crítica.**

Videoconferencia — [PENDIENTE DE CONFIRMACIÓN]
Sesión teórica:
**Traducir un diseño con contexto y restricciones — 90 minutos.** 20 min: distinguir modelo, cliente, MCP y herramienta; 25 min: seleccionar un nodo y leer estructura, tokens, componentes y anotaciones; 25 min: relacionarlos con componentes y estados existentes, incluyendo límites de lo que una imagen permite inferir; 20 min: resolver discrepancias y mostrar el retorno de una corrección a Figma. Herramientas: Figma Professional o superior y Claude Code/Codex con MCP validado. Valor: controlar la traducción entre representaciones. Relación con T4: define las evidencias que deben conservarse del intercambio.

Videoconferencia — [PENDIENTE DE CONFIRMACIÓN]
Sesión práctica:
**Conectar, implementar y contrastar el mismo flujo — 90 minutos.** 15 min: recuperar mediante MCP el nodo preparado y guardar su procedencia; 35 min: delegar la integración usando la especificación y los componentes disponibles; 25 min: contrastar visualmente y en el navegador, reutilizar la skill, repetir escenarios y corregir diferencias; 15 min: devolver la decisión al diseño, registrar G4 y realizar revisión cruzada. Artefacto esperado: T4, con intercambio verificable, implementación y comparación razonada. Valor: preservar intención y reglas a través de herramientas diferentes.

### S5 — Iterar, reproducir y entregar el sistema

Subtema:
Validación humana, detección de regresiones y mantenimiento de especificaciones. Diferencias entre ejecutar una prueba, obtener evidencia suficiente y aceptar una versión.

Subtema:
Traceability y decision logs: propagación de cambios, contexto de continuidad y documentación generada por el agente. Transferencia y reproducción del prototipo.

Trabajo evaluable:
**T5. Sistema reutilizable y prototipo funcional reproducible.**

Entregar el sistema acumulado de S1–S4: contexto, instrucciones, especificaciones, contratos, skill, referencias Figma, implementación, decisiones e informes. Incorporar un cambio acotado: actualizar su especificación, delegarlo, validar el nuevo comportamiento y repetir los criterios anteriores. Proporcionar instrucciones de arranque y reanudación y evidenciar una reproducción desde el paquete compartido sin depender del historial privado del chat. Competencia: mantener un sistema coherente y producir un resultado funcional cuya construcción y validación pueden inspeccionarse.

Evaluación:
Revisión docente del paquete, demostración registrada y reproducción cruzada de un escenario y un caso límite: claridad de estrategia, 20 %; coherencia entre artefactos, 20 %; funcionalidad respecto al alcance y contratos, 25 %; validación y reproducción, 20 %; trazabilidad y reutilización, 15 %. Esos pesos se aplican al componente de proyecto final del 50 %. Para G5 el alumno explica qué acepta, con qué evidencia y qué limitaciones permanecen. Adjuntar revisión crítica de la reproducción del proyecto de un compañero como componente de participación.

**52 % de la nota final: 50 % proyecto final + 2 % revisión crítica.**

Videoconferencia — [PENDIENTE DE CONFIRMACIÓN]
Sesión teórica:
**Cambiar el sistema sin perder el control — 90 minutos.** 20 min: clasificar un fallo de contexto, especificación, ejecución o herramienta; 25 min: propagar una decisión a los artefactos afectados y definir qué debe mantenerse; 25 min: combinar comprobación estructural, contrato, comportamiento y revisión humana; 20 min: preparar un paquete reproducible y una nota de continuidad con decisiones pendientes. Herramientas: agente, editor, navegador, Git o versiones exportadas verificables. Valor: mantener el sistema entre iteraciones. Relación con T5: prepara la prueba de cambio y el protocolo de entrega.

Videoconferencia — [PENDIENTE DE CONFIRMACIÓN]
Sesión práctica:
**Prueba de continuidad y entrega — 90 minutos.** 15 min: elegir y especificar un cambio pequeño; 25 min: delegarlo, revisar el registro y aplicar la corrección; 20 min: repetir escenarios anteriores y registrar resultados; 20 min: intercambio de paquetes por parejas, reproducción y explicación del criterio de aceptación; 10 min: G5, demostración breve registrada y entrega. Artefacto esperado: T5 con prototipo funcional, informe antes/después y evidencia de reproducción. Valor: comprobar que el resultado depende de un sistema compartible y de decisiones explícitas.

## E. MATERIALES QUE DEBEN ESTAR PREPARADOS EN EL AULA

Los recursos siguientes son **materiales a preparar**, no archivos que se afirme que ya existen. El paquete completo de S1–S5 debe publicarse y comprobarse **al menos 15 días antes del inicio del módulo**. No basta con preparar cada semana quince días antes de su propia sesión. Al no existir fecha de inicio, la fecha concreta queda **[PENDIENTE DE CONFIRMACIÓN]**.

### Recursos comunes

- Guía del curso, agenda, cinco enunciados y rúbricas; ejemplo resuelto de un proyecto distinto al del alumno, pero igualmente pequeño.
- Starter probado con interfaz, backend mínimo, contrato de datos, casos de ejemplo y comprobaciones. Guía de instalación y de arranque; dependencias y versiones documentadas. No se pedirá construir infraestructura durante el curso.
- Una ruta docente principal con **Claude Code o Codex**, editor/IDE, terminal y navegador; guía equivalente para la alternativa admitida. Evitar que el alumnado tenga que aprender ambos clientes.
- Cuenta de pago OpenAI Plus, Claude Pro o Gemini, tal como establece el documento docente; Figma Professional o superior y nivel intermedio de Figma. Debe verificarse por separado el acceso efectivo al cliente de ejecución y a MCP elegido: el planning no presupone equivalencia entre una cuenta conversacional y todas las capacidades del entorno.
- Copia editable de un pequeño archivo Figma, componentes necesarios, datos ficticios y acceso comprobado al nodo docente.
- Plantillas de contexto, instrucciones, especificación, historia, tarea, contrato, skill, revisión, decision log y continuidad. Sus versiones iniciales y ejemplos completos deben poder descargarse desde el aula.
- Guía de incidencias del entorno, contexto Figma previamente capturado y demostración grabada de lectura/escritura MCP. Estos recursos permiten recuperar una sesión interrumpida; la evidencia de integración se completará con una conexión operativa antes de darla por adquirida.
- Instrucciones para compartir entregas y reproducirlas sin credenciales ni referencias privadas inaccesibles; procedimiento sencillo de versionado con Git o paquetes de versiones identificadas.

La documentación oficial de Figma describe recuperación de contexto y escritura en el canvas; la disponibilidad concreta debe comprobarse para el cliente del aula. Esa capacidad actual no se atribuye retrospectivamente al repositorio analizado. [Figma MCP](https://developers.figma.com/docs/figma-mcp-server/), [conexión del servidor](https://developers.figma.com/docs/figma-mcp-server/remote-server-installation/).

### Materiales por semana

| Semana | Material previo | Pregrabado de apoyo y repaso — duración propuesta | Lecturas/documentación seleccionadas | Archivos o plantillas que recibe el alumno | Software/cuentas |
|---|---|---|---|---|---|
| S1 | Brief breve o referencia de una interacción; guía de acceso al entorno. Puede partir del caso docente si no dispone de proyecto. | «Anatomía de un prompt y mapa de archivos», 12 min; «Primer acceso al entorno», 8 min. | Documento de AI Prompt Strategy, presentación y objetivos; selección de [context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents). | Dossier vacío y ejemplo, mapa de fuentes, instrucciones, prompt de arranque y registro de decisiones. | Cuenta de IA, Claude Code o Codex, editor/IDE, navegador; acceso a Figma preparado. |
| S2 | Dossier T1 y observaciones recibidas. | «JSON/YAML: tipos, campos y errores frecuentes», 12 min; «Estados y criterios observables», 10 min. | [JSON](https://www.json.org/json-en.html), [YAML](https://yaml.org/) y guía docente de escenarios y contratos. | Especificación YAML, historia y tarea reducidas, contrato y datos JSON, mapa de estados, checklist de referencias y validaciones listas para usar. | Mismo entorno de S1 y verificaciones estructurales preparadas. |
| S3 | T2 revisado y starter accesible. | «Un loop con intervención humana», 12 min; «Una skill y una nota de continuidad», 10 min. | Guía docente del cliente elegido; selección de [MCP](https://modelcontextprotocol.io/docs/getting-started/intro) para distinguir contexto y herramientas. | Starter, tareas de ejemplo, plantilla de skill con dos casos, registro de ejecución, formulario de gate y nota de reanudación. | Claude Code o Codex, editor/terminal, navegador y entorno local configurado. |
| S4 | T3 funcional. La referencia Figma docente, su nodo y permisos están preparados por el aula; usar un archivo propio es opcional. | «Extraer contexto Figma mediante MCP», 12 min; «Comparar y devolver una decisión al diseño», 10 min. | [Reglas para Figma MCP](https://developers.figma.com/docs/figma-mcp-server/add-custom-rules/) y [procedimientos reutilizables para Figma](https://developers.figma.com/docs/figma-mcp-server/create-skills/). | Archivo Figma editable docente, ficha de ingestión, tabla componente/regla/resultado, checklist visual y funcional, ejemplo de diferencia resuelta y captura de contingencia. | Figma Professional o superior; cliente y conexión MCP verificados; navegador y herramientas de inspección. |
| S5 | T4 y todos los casos aceptados, con registro de diferencias. | «Cambios y regresiones», 12 min; «Reproducir desde un paquete compartido», 10 min. | Guía docente de decisión, evidencia y reproducción; [tutorial oficial de Git](https://git-scm.com/docs/gittutorial) como apoyo al versionado. | Solicitud de cambio, matriz criterio/evidencia/versión, decision log, README de entrega, protocolo de reproducción y rúbrica final. | Mismo entorno; Git o sistema de versiones exportadas; aula para intercambio y entrega. |

Los vídeos propuestos suman **106 minutos de apoyo opcional**. Sus contenidos se trabajan también en las sesiones; no sustituyen tiempo de práctica evaluable. La selección bibliográfica es acotada y funcional, no una lista de lectura completa obligatoria.

### Preparación y comprobación del aula

El docente debe dejar listo, antes del límite de 15 días: paquetes descargables, permisos de diseño, enlaces y versiones de documentación, vídeos accesibles, enunciados y rúbricas, ejemplo de las cinco entregas y una prueba del starter con el entorno admitido. Cada recurso debe indicar semana, propósito, versión y responsable de mantenimiento. Si cambia una herramienta, actualizar la guía y registrar el cambio sin alterar silenciosamente los criterios de evaluación.

### Control de calidad del planning

| Comprobación solicitada | Resultado |
|---|---|
| Exactamente cinco semanas | Sí: S1, S2, S3, S4 y S5. |
| Exactamente dos videoconferencias por semana | Sí: diez sesiones, con una teórica y una práctica por semana. |
| Quince horas | Sí bajo la distribución propuesta: diez agendas de 90 min = 900 min. Cómputo institucional síncrono/asíncrono pendiente. |
| Actividad evaluable cada semana | Sí: T1–T5, con producción, competencia y evaluación explícitas. |
| Evaluación suma 100 % | Sí: 12 + 12 + 12 + 12 + 52 = 100. Reparto pendiente de validación académica. |
| Cada trabajo produce evidencia observable | Sí: dossier, contrato, incremento y skill, integración Figma, paquete reproducido. |
| Progresión acumulativa | Sí: cada T reutiliza los archivos y criterios del anterior, sobre el mismo flujo. |
| Prompting como arquitectura; instrucciones/contexto/specs/prompts | S1, retomado en S3 y S5. |
| Markdown, JSON y YAML por función | S1–S2; contratos e informes reutilizados después. |
| Objetivo, scope, requisitos, aceptación, edge cases y spec-driven development | S1–S2, antes de la implementación de S3. |
| Agentic loops, contexto y skills | S3; reutilización y reanudación en S4–S5. |
| IDE, CLI y MCP | S1 orienta, S3 opera y S4 conecta Figma. |
| Figma ↔ agente ↔ implementación | S4: recuperación de contexto, implementación y retorno de decisión al diseño con capacidad verificada. |
| Validación humana, trazabilidad y decisiones | G1–G5 y registro acumulativo; escritura del registro delegada y aceptación humana separadas. |
| Iteración sin regresiones y prototipo funcional | Primer flujo conectado en S3; contraste en S4; cambio y reproducción en S5. |
| Comprensible sin conocer el repositorio | Sí: el planning utiliza un caso elegido por el alumno. Las referencias al código quedan en el análisis de fuentes. |
| Ausencia de nombres propios del producto en el planning | Sí: D y los enunciados son agnósticos al proyecto. |
| Fechas, herramientas y características sin inventar | Horarios pendientes; herramientas ancladas en fuentes. Los recursos docentes y capacidades por preparar están etiquetados como propuestas y requieren prueba previa. |
| Coincidencia con el resultado del documento docente | Sí: sistema de archivos reutilizable, estrategia, especificaciones, ejecución con agente y Figma, registro y prototipo funcional bajo validación humana. |
| Conformidad íntegra con criterios académicos SHIFTA | No certificable aún: falta identificar o recibir el documento institucional aplicable. Se cumplen los requisitos explícitos del encargo. |

**Comprobaciones realizadas para este trabajo:** inventario con `rg`, lecturas de documentación y código, consultas de solo lectura a Git, parseo de las especificaciones JSON e inspección de referencias, lectura de fuentes en Drive y consulta de documentación técnica oficial. No se ejecutaron tests ni builds del producto. El único archivo creado para esta entrega es este documento; no se modificó la implementación.

## F. VACÍOS O DECISIONES PENDIENTES

1. **Criterios académicos oficiales aplicables.** No se ha identificado un documento institucional separado que permita verificar todas sus exigencias. El plan docente complementario está titulado «AI for Interactive design»; debe confirmarse su aplicabilidad, especialmente el reparto 40 % ejercicios / 10 % participación / 50 % final. La distribución semanal presentada permanece como propuesta.
2. **Temario de referencia.** Falta el documento concreto. Se ha respetado la granularidad solicitada mediante tema, contenido, ejercicio, herramienta, valor y minutos por sesión, sin incorporar contenido comercial ajeno.
3. **Calendario y cómputo de horas.** Faltan fecha de inicio, días, horas y zona horaria del curso. También debe confirmarse si las 15 horas corresponden a videoconferencias; de incluir carga asíncrona obligatoria, habrá que redistribuir los minutos manteniendo las diez sesiones.
4. **Entorno docente definitivo y accesos.** Elegir Claude Code o Codex como ruta principal y comprobar el acceso del alumnado, las capacidades MCP de lectura y retorno a Figma y los permisos del archivo de práctica. Confirmar cualquier requisito adicional antes de publicar los materiales; no se presupone cubierto por la suscripción conversacional.
