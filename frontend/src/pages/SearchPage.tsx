import { CircleAlert, LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { ApiError, searchArxiv, type SearchResult } from "../api";
import { Header } from "../components/Header";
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
    <div role="status" className="mt-10">
      <p className="text-[17px] text-muted">Searching arXiv. It can take up to 20 seconds to answer.</p>
      <div className="mt-7 animate-pulse" aria-hidden>
        {[0, 1, 2].map((row) => (
          <div key={row} className="grid gap-x-8 gap-y-3 border-t border-rule py-8 md:grid-cols-[4rem_1fr]">
            <div className="h-5 w-12 rounded bg-desk" />
            <div>
              <div className="h-6 w-3/5 rounded bg-desk" />
              <div className="mt-3 h-4 w-2/5 rounded bg-desk" />
              <div className="mt-5 h-4 w-11/12 rounded bg-desk" />
              <div className="mt-2.5 h-4 w-10/12 rounded bg-desk" />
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
        <Link to="/" className="rounded px-2 py-2 text-muted transition-colors hover:text-ink">
          Upload a PDF
        </Link>
      </Header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-5 pt-10 pb-20 sm:px-8">
        <h1 className="sr-only">Search results</h1>
        <div className="max-w-2xl">
          <SearchBar key={query} initial={query} />
        </div>
        <Results key={`results-${query}`} query={query} />
      </main>
      <footer className="border-t border-rule">
        <p className="mx-auto max-w-5xl px-5 py-6 text-sm text-muted sm:px-8">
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

  if (!query) return <p className="mt-8 text-[17px] text-muted">Type a topic, a title, an author or an arXiv link.</p>;

  if (error && !results)
    return (
      <div role="alert" className="mt-10">
        <p className="flex max-w-2xl gap-3 text-lg leading-relaxed text-alert">
          <CircleAlert size={22} className="mt-1 shrink-0" aria-hidden />
          {error}
        </p>
        <button
          type="button"
          onClick={retry}
          className="mt-5 h-11 rounded-md border border-ink px-5 font-semibold text-ink transition-colors hover:bg-ink hover:text-white"
        >
          Search again
        </button>
      </div>
    );

  if (!results) return <Skeleton />;

  if (!results.length)
    return (
      <div className="mt-10" role="status">
        <h2 className="text-2xl font-semibold tracking-tight text-ink">arXiv has nothing for this search</h2>
        <p className="mt-2 max-w-[62ch] text-[17px] leading-relaxed text-muted">
          Check the spelling or try fewer words. If you have the paper as a file,{" "}
          <Link to="/" className="font-semibold text-teal underline underline-offset-4">
            upload the PDF
          </Link>
          .
        </p>
      </div>
    );

  return (
    <>
      <p role="status" className="mt-9 mb-6 text-[17px] text-muted">
        {total === 1 ? "1 paper on arXiv" : `${total.toLocaleString("en")} papers on arXiv, best matches first`}
      </p>
      <ol className="border-b border-rule">
        {results.map((paper) => (
          <Result key={paper.id} paper={paper} />
        ))}
      </ol>
      <div className="mt-8" aria-live="polite">
        {error && (
          <p className="mb-4 flex gap-2.5 text-[15px] font-medium text-alert">
            <CircleAlert size={20} className="shrink-0" aria-hidden />
            {error}
          </p>
        )}
        {next !== null && (
          <button
            type="button"
            disabled={loadingMore}
            onClick={more}
            className="inline-flex h-11 items-center gap-2 rounded-md border border-ink px-5 font-semibold text-ink transition-colors hover:bg-ink hover:text-white disabled:opacity-70"
          >
            {loadingMore && <LoaderCircle size={18} className="animate-spin" aria-hidden />}
            {loadingMore ? "Loading" : "Show more papers"}
          </button>
        )}
      </div>
    </>
  );
}
