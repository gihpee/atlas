import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@astryxdesign/core/reset.css";
import "@astryxdesign/core/astryx.css";
// Шрифты темы «Атлас» лежат в сборке: политика CSP не пускает сторонние шрифты.
import "@fontsource/pt-sans/400.css";
import "@fontsource/pt-sans/700.css";
import "@fontsource/pt-sans/400-italic.css";
import "@fontsource/pt-sans-narrow/700.css";
import "@fontsource/pt-mono/400.css";
import { App } from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
