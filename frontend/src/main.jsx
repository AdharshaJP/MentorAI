// Application entry point.
// StrictMode intentionally runs effects twice in development to surface
// side-effect bugs early — remove it only if a third-party lib breaks.

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App";

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <App />
  </StrictMode>
);
