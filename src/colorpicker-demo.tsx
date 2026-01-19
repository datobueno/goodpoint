import React from "react";
import ReactDOM from "react-dom/client";
import ColorPickerDemo from "./examples/ColorPickerDemo";
import "./index.css";

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <ColorPickerDemo />
  </React.StrictMode>
);
