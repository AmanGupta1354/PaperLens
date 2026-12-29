import { LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { ApiError, searchArxiv, type SearchResult } from "../api";
import { Header, navLink } from "../components/Header";
import { Problem } from "../components/Problem";
import { Result } from "../components/Result";
import { SearchBar } from "../components/SearchBar";

const message = (reason: unknown) =>
  reason instanceof ApiError ? reason.message : "The search didn't work. Try again.";

function useSearch(query: string) {
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [total, setTotal] = useState(0);
  const [next, setNext] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    setResults(null);
    setNext(null);
    setError(null);
    setLoadingMore(false);
    if (!query) return;
    const controller = new AbortController();
    searchArxiv(query, 0, controller.signal)
      .then((page) => {
        setResults(page.results);
        setTotal(page.total);
        setNext(page.next);
      })
      .catch((reason) => {
        if (!controller.signal.aborted) setError(message(reason));
      });
    return () => controller.abort();
  }, [query, attempt]);

  async function more() {
    if (next === null || loadingMore) return;
    setLoadingMore(true);
    setError(null);
    try {
      const page = await searchArxiv(query, next);
      setResults((before) => {
        // A paper can move between pages while arXiv adds new ones.
        const known = new Set(before?.map((paper) => paper.id));
        return [...(before ?? []), ...page.results.filter((paper) => !known.has(paper.id))];
      });
      setNext(page.next);
    } catch (reason) {
      setError(message(reason));
    }
    setLoadingMore(false);
  }

  return { results, total, next, error, loadingMore, more, retry: () => setAttempt(attempt + 1) };
}

function Skeleton() {
  return (
    <div role="status">
      <p className="mt-8 mb-4 text-muted">Searching arXiv. It can take up to 20 seconds to answer.</p>
      <div className="framed animate-pulse divide-y divide-line px-5 sm:px-7" aria-hidden>
        {[0, 1, 2].map((row) => (
          <div key={row} className="grid gap-x-8 gap-y-3 py-7 md:grid-cols-[4.5rem_1fr]">
            <div className="h-6 w-14 rounded bg-line" />
            <div>
              <div className="h-6 w-3/5 rounded bg-line" />
              <div className="mt-3 h-4 w-2/5 rounded bg-line" />
              <div className="mt-5 h-4 w-11/12 rounded bg-line" />
              <div className="mt-2.5 h-4 w-10/12 rounded bg-line" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function SearchPage() {
  const [params] = useSearchParams();
  const query = (params.get("q") ?? "").trim();
  // The key starts each search fresh, so an answer never lands under another query.
  return (
    <div className="flex min-h-screen flex-col">
      <Header>
        <Link to="/" className={navLink}>
          Upload a PDF
        </Link>
      </Header>
      <main id="main" className="mx-auto w-full max-w-[72rem] flex-1 px-[var(--side)] pt-6 pb-16">
        <h1 className="sr-only">Search results</h1>
        <div className="max-w-2xl">
          <SearchBar key={query} initial={query} />
        </div>
        <Results key={`results-${query}`} query={query} />
      </main>
      <footer>
        <p className="mx-auto max-w-[72rem] px-[var(--side)] py-6 text-sm text-muted">
          Thank you to arXiv for use of its open access interoperability.
        </p>
      </footer>
    </div>
  );
}

function Results({ query }: { query: string }) {
  const { results, total, next, error, loadingMore, more, retry } = useSearch(query);

  useEffect(() => {
    document.title = query ? `${query} | PaperLens` : "Search arXiv | PaperLens";
  }, [query]);

  if (!query) return <p className="mt-8 text-muted">Type a topic, a title, an author or an arXiv link.</p>;

  if (error && !results)
    return (
      <div role="alert" className="mt-9">
        <Problem className="text-lg">{error}</Problem>
        <button type="button" onClick={retry} className="btn mt-5">
          Search again
        </button>
      </div>
    );

  if (!results) return <Skeleton />;

  if (!results.length)
    return (
      <div className="mt-10" role="status">
        <h2 className="text-2xl">arXiv has nothing for this search</h2>
        <p className="mt-2 max-w-[62ch] leading-relaxed text-muted">
          Check the spelling or try fewer words. If you have the paper as a file,{" "}
          <Link to="/" className="link underline">
            upload the PDF
          </Link>
          .
        </p>
      </div>
    );

  return (
    <>
      <p role="status" className="mt-8 mb-4 text-muted">
        {total === 1 ? "1 paper on arXiv" : `${total.toLocaleString("en")} papers on arXiv, best matches first`}
      </p>
      <ol className="framed divide-y divide-line px-5 sm:px-7">
        {results.map((paper) => (
          <Result key={paper.id} paper={paper} />
        ))}
      </ol>
      <div className="mt-6" aria-live="polite">
        {error && <Problem className="mb-4 text-[15px]">{error}</Problem>}
        {next !== null && (
          <button
            type="button"
            disabled={loadingMore}
            onClick={more}
            className="btn"
          >
            {loadingMore && <LoaderCircle size={18} className="animate-spin" aria-hidden />}
            {loadingMore ? "Loading" : "Show more papers"}
          </button>
        )}
      </div>
    </>
  );
}
