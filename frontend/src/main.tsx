import "@fontsource-variable/bodoni-moda/opsz.css";
import "@fontsource-variable/instrument-sans";
import "@fontsource-variable/source-serif-4";
import "./index.css";

import { StrictMode, useLayoutEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes, useLocation, useNavigationType, useSearchParams } from "react-router-dom";

import { Background } from "./background/Background";
import { Home } from "./pages/Home";
import { NotFound } from "./pages/NotFound";
import { ReportPage } from "./pages/ReportPage";
import { SearchPage } from "./pages/SearchPage";

/** A new page or a new search starts at the top. Going back keeps the browser's own position. */
function StartAtTop() {
  const { pathname } = useLocation();
  const query = useSearchParams()[0].get("q");
  const back = useNavigationType() === "POP";
  useLayoutEffect(() => {
    if (!back) window.scrollTo({ top: 0, behavior: "instant" });
  }, [pathname, query, back]);
  return null;
}

function App() {
  return (
    <>
      <StartAtTop />
      <a
        href="#main"
        className="absolute top-2 left-2 z-50 -translate-y-[200%] rounded bg-accent px-4 py-2.5 font-semibold text-on-accent focus:translate-y-0"
      >
        Skip to the content
      </a>
      <Background quiet={useLocation().pathname !== "/"} />
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="/report/:id" element={<ReportPage />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
