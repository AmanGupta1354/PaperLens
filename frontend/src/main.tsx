import "@fontsource-variable/instrument-sans";
import "@fontsource-variable/source-serif-4";
import "./index.css";

import { StrictMode, useLayoutEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes, useLocation, useNavigationType, useSearchParams } from "react-router-dom";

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

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <StartAtTop />
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="/report/:id" element={<ReportPage />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
