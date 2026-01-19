import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import ColorPickerDemo from "./examples/ColorPickerDemo";
import "./index.css";

// Para ver el demo del color picker, agrega ?demo=colorpicker a la URL
// Ej: http://localhost:5173/?demo=colorpicker
const urlParams = new URLSearchParams(window.location.search);
const demoMode = urlParams.get("demo");

const RootComponent = demoMode === "colorpicker" ? ColorPickerDemo : App;

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <RootComponent />
  </React.StrictMode>
);
