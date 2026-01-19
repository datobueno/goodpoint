import React, { useState } from "react";
import { DocumentColorsPalette } from "../components/DocumentColorsPalette";

const ColorPickerDemo: React.FC = () => {
  const documentColors = ["interesante", "buscar", "azul", "negro", "purpura", "término clave"];
  const [selectedColor, setSelectedColor] = useState("buscar");

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#f6f7fb] p-8">
      <div className="rounded-full bg-white px-4 py-3 shadow-[0_14px_32px_rgba(15,23,42,0.16)]">
        <DocumentColorsPalette
          documentColors={documentColors}
          selectedColor={selectedColor}
          onSelectColor={setSelectedColor}
        />
      </div>
    </div>
  );
};

export default ColorPickerDemo;
