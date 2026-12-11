import "@fontsource/ubuntu-sans/400.css";
import "@fontsource/ubuntu-sans/500.css";
import "@fontsource/ubuntu-sans/600.css";
import "@fontsource/ubuntu-sans-mono/400.css";
import "./styles/app.scss";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
