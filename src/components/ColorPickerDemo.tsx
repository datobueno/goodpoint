import React, { useState } from "react";
import HighlightMatchesCard from "../components/HighlightMatchesCard";

/**
 * Demo del componente HighlightMatchesCard con color picker mejorado
 * 
 * Para probar:
 * 1. Haz hover sobre el texto → aparece la línea negra y el texto no resaltado se atenúa
 * 2. Haz clic en el texto resaltado verde → se abre el color picker
 * 3. En modo "idle": ves los colores detectados en el documento
 * 4. Haz clic en el botón "+" → cambia a modo "add" y ves los colores del sistema disponibles
 * 5. Haz clic en un color del sistema → se agrega al documento y cambia el highlight
 * 6. El color agregado desaparece del modo "add" y aparece en modo "idle"
 */
const ColorPickerDemo: React.FC = () => {
  // Colores predefinidos del sistema (todos los disponibles)
  const systemColors = [
    "negro",
    "interesante", // amarillo
    "buscar", // rosa/rojo
    "purpura",
    "azul",
    "término clave", // verde
    "naranja",
  ];

  // Colores detectados en el documento actual (simulado)
  const [documentColors, setDocumentColors] = useState([
    "término clave", // verde (el que tiene el highlight por defecto)
  ]);

  // Color actual del highlight
  const [currentColor, setCurrentColor] = useState("#5FB236"); // verde

  // Manejar cambio de color
  const handleColorChange = (newColor: string) => {
    console.log("Color cambiado a:", newColor);
    setCurrentColor(newColor);
  };

  // Manejar agregar color al documento (cuando se selecciona en modo "add")
  const handleAddColorToDocument = (colorName: string) => {
    console.log("Agregando color al documento:", colorName);
    if (!documentColors.includes(colorName)) {
      setDocumentColors((prev) => [...prev, colorName]);
    }
  };

  // Datos de ejemplo para el highlight
  const exampleMatches = [
    {
      id: "1",
      prefix: "[DEF]",
      text: "Algorithmic mimicry refers to the way AI systems replicate patterns from training data without genuine understanding.",
      source: "Introduction · Chapter 1",
    },
    {
      id: "2",
      prefix: "[EJ]",
      text: "LLMs like GPT-4 can generate human-like text by statistically predicting the next word based on vast datasets.",
      source: "Technical Background · Chapter 2",
    },
    {
      id: "3",
      prefix: "[DEF]",
      text: "Anthropomorphic projection occurs when humans attribute human-like qualities to non-human entities.",
      source: "Philosophical Framework · Chapter 3",
    },
  ];

  return (
    <div className="min-h-screen bg-white p-8">
      <div className="container mx-auto max-w-4xl space-y-8">
        <header className="space-y-2">
          <h1 className="text-3xl font-bold">Color Picker Demo</h1>
          <p className="text-muted-foreground">
            Prueba el color picker integrado en HighlightMatchesCard
          </p>
        </header>

        <div className="rounded-lg border border-border bg-muted/30 p-6">
          <h2 className="mb-4 text-lg font-semibold">Instrucciones</h2>
          <ol className="list-inside list-decimal space-y-2 text-sm">
            <li>Haz hover sobre el highlight → aparece la línea negra a la izquierda</li>
            <li>Haz clic en el texto resaltado verde → se abre el color picker</li>
            <li>
              <strong>Modo "idle":</strong> Muestra los colores detectados en el documento (
              {documentColors.length})
            </li>
            <li>Haz clic en el botón "+" → cambia a modo "add"</li>
            <li>
              <strong>Modo "add":</strong> Muestra colores del sistema disponibles para agregar
            </li>
            <li>Haz clic en un color del sistema → se agrega al documento</li>
            <li>El color agregado desaparece del modo "add" y aparece en modo "idle"</li>
          </ol>
        </div>

        {/* Estado actual (debug) */}
        <div className="rounded-lg border border-border bg-blue-50 p-4">
          <h3 className="mb-2 text-sm font-semibold">Estado actual (debug)</h3>
          <div className="space-y-1 text-xs">
            <div>
              <strong>Document colors:</strong> {documentColors.join(", ")}
            </div>
            <div>
              <strong>System colors:</strong> {systemColors.join(", ")}
            </div>
            <div>
              <strong>Available to add:</strong>{" "}
              {systemColors.filter((c) => !documentColors.includes(c)).join(", ")}
            </div>
            <div>
              <strong>Current highlight color:</strong>{" "}
              <span
                className="inline-block rounded px-2 py-0.5"
                style={{ backgroundColor: currentColor, color: "white" }}
              >
                {currentColor}
              </span>
            </div>
          </div>
        </div>

        {/* Componente HighlightMatchesCard */}
        <div className="space-y-4">
          <h2 className="text-xl font-semibold">Ejemplo de Highlight</h2>
          <HighlightMatchesCard
            label="01.15"
            title="Who am AI Deconstructing Identity in..."
            excerpt="Shinto kami veneration or reactions to early chatbots like ELIZA, linguistic dissection uncovers AI's use of "I" as a statistical artifact of training data, devoid of subjective grounding, while Austin and Searle's speech-act theory..."
            highlightText="linguistic dissection uncovers AI's use of "I" as a statistical artifact of training data"
            matches={exampleMatches}
            matchLabel={`${exampleMatches.length} quotes matched`}
            initialExpanded={false}
            highlightColor={currentColor}
            onHighlightColorChange={handleColorChange}
            documentColors={documentColors}
            systemColors={systemColors}
            isActive={false}
          />
        </div>

        {/* Segundo ejemplo sin matches */}
        <div className="space-y-4">
          <h2 className="text-xl font-semibold">Ejemplo sin matches</h2>
          <HighlightMatchesCard
            label="02.08"
            title="Philosophical implications of AI consciousness"
            excerpt="The question of whether artificial intelligence can achieve genuine consciousness remains one of the most profound challenges in philosophy of mind and cognitive science."
            highlightText="artificial intelligence can achieve genuine consciousness"
            matches={[]}
            initialExpanded={false}
            highlightColor="#FFD400"
            onHighlightColorChange={handleColorChange}
            documentColors={documentColors}
            systemColors={systemColors}
            isActive={false}
          />
        </div>
      </div>
    </div>
  );
};

export default ColorPickerDemo;

