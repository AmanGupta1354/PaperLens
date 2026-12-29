import { useEffect } from "react";
import { Link } from "react-router-dom";

import { Header } from "../components/Header";

export function NotFound() {
  useEffect(() => {
    document.title = "Page not found | PaperLens";
  }, []);
  return (
    <>
      <Header />
      <main id="main" className="px-[var(--side)] py-[12vh]">
        <h1 className="text-[2.6rem]">This page doesn't exist</h1>
        <p className="mt-3 text-lg text-muted">
          Go to the{" "}
          <Link to="/" className="link underline">
            home page
          </Link>{" "}
          to find or upload a paper.
        </p>
      </main>
    </>
  );
}
