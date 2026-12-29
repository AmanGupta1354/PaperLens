import { Link } from "react-router-dom";

import { Header } from "../components/Header";

export function NotFound() {
  return (
    <>
      <Header />
      <main className="mx-auto max-w-3xl px-5 py-20 sm:px-8">
        <h1 className="text-3xl font-semibold tracking-tight text-ink">This page doesn't exist</h1>
        <p className="mt-3 text-lg text-muted">
          Go to the <Link to="/" className="font-semibold text-teal underline underline-offset-4">home page</Link> to
          find or upload a paper.
        </p>
      </main>
    </>
  );
}
