import { LoaderCircle, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getLibrary, messageOf, removePaper, type Library, type ListedPaper } from "../api";
import { Header } from "../components/Header";
import { Problem } from "../components/Problem";
import { SearchBar } from "../components/SearchBar";
import { UploadZone } from "../components/UploadZone";
import { useConfig } from "../useConfig";

const LOOK_AGAIN_MS = 4000;
const isRunning = (paper: ListedPaper) => paper.status === "queued" || paper.status === "running";
const day = (time: string) => new Date(time).toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric" });

function useLibrary() {
  const [library, setLibrary] = useState<Library | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback((signal?: AbortSignal) => {
    return getLibrary(signal)
      .then((answer) => {
        setLibrary(answer);
        setError(null);
      })
      .catch((reason) => {
        if (!signal?.aborted) setError(messageOf(reason));
      });
  }, []);

  const running = library?.papers.some(isRunning) ?? false;
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    const timer = running ? window.setInterval(() => void load(controller.signal), LOOK_AGAIN_MS) : undefined;
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [load, running]);
  return { library, error, load };
}

function State({ paper }: { paper: ListedPaper }) {
  if (isRunning(paper))
    return (
      <span className="inline-flex items-center gap-2 text-accent">
        <LoaderCircle size={16} className="animate-spin" aria-hidden />
        Being analysed
      </span>
    );
  if (paper.status === "failed") return <span className="text-coral">Analysis stopped</span>;
  if (!paper.issues) return <>{paper.issues === null ? "Overview only" : "No issues"}</>;
  return <>{paper.issues === 1 ? "1 issue" : `${paper.issues} issues`}</>;
}

function Row({ paper, onRemoved }: { paper: ListedPaper; onRemoved: () => Promise<void> }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const name = paper.title ?? paper.filename;
  const uploaded = paper.source === "upload";

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await removePaper(paper.id);
      await onRemoved();
    } catch (reason) {
      setError(messageOf(reason));
      setBusy(false);
    }
  }

  return (
    <li className="py-4.5">
      <div className="flex items-start gap-x-5">
        <div className="min-w-0 flex-1 md:grid md:grid-cols-[minmax(0,1fr)_9.5rem] md:gap-x-6">
          <div className="min-w-0">
            <Link
              to={`/report/${paper.id}`}
              className="font-paper text-[1.15rem] leading-snug font-semibold break-words transition-colors hover:text-accent-strong"
            >
              {name}
            </Link>
            <p className="mt-1 text-sm break-words text-muted">
              {paper.title && `${paper.filename}, `}
              {paper.page_count > 0 && `${paper.page_count === 1 ? "1 page" : `${paper.page_count} pages`}, `}
              added {day(paper.added_at)}
            </p>
          </div>
          <p className="text-[15px] max-md:mt-1.5 md:pt-0.5">
            <State paper={paper} />
          </p>
        </div>
        <button
          type="button"
          aria-expanded={asking}
          aria-label={`${uploaded ? "Delete" : "Remove"}: ${name}`}
          title={uploaded ? "Delete" : "Remove from your papers"}
          disabled={uploaded && isRunning(paper)}
          onClick={() => setAsking(!asking)}
          className="-mt-1.5 grid size-11 shrink-0 place-items-center rounded-md text-muted transition-colors hover:text-coral disabled:opacity-40 disabled:hover:text-muted"
        >
          <Trash2 size={18} aria-hidden />
        </button>
      </div>
      {asking && (
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-3 border-l-2 border-coral pl-4">
          <p className="max-w-[52ch] text-[15px]">
            {uploaded
              ? "Delete this report and your questions about it? This can't be undone."
              : "Remove this paper from your list, with your questions about it? The report itself stays."}
          </p>
          <div className="flex gap-3">
            <button type="button" disabled={busy} className="btn btn-danger" onClick={() => void remove()}>
              {uploaded ? "Delete" : "Remove"}
            </button>
            <button type="button" className="btn" onClick={() => setAsking(false)}>
              Keep
            </button>
          </div>
          {error && (
            <Problem alert className="text-[15px]">
              {error}
            </Problem>
          )}
        </div>
      )}
    </li>
  );
}

function Today({ used, limit }: Library["today"]) {
  if (!limit) return null;
  const left = Math.max(0, limit - used);
  return (
    <p className="text-sm text-muted">
      {left === 0 ? "No new papers left today. More are possible after midnight UTC." : `${left} of ${limit} new papers left today`}
    </p>
  );
}

/** The first page after signing in: start a paper, or open one from before. */
export function PapersPage() {
  const { config, error: configError } = useConfig();
  const { library, error, load } = useLibrary();

  useEffect(() => {
    document.title = "Your papers | PaperLens";
  }, []);

  return (
    <>
      <Header />
      <main id="main" className="mx-auto w-full max-w-[72rem] px-[var(--side)] pt-6 pb-16">
        <h1 className="text-[clamp(2.3rem,4.4vw,3.8rem)]">Which paper is next?</h1>
        <div className="mt-8 grid gap-x-[clamp(2rem,4vw,3.5rem)] gap-y-8 lg:grid-cols-2">
          <SearchBar />
          <div>
            <p className="mb-1.5 text-sm font-semibold">Or use your own file</p>
            <UploadZone config={config} configError={configError} />
          </div>
        </div>

        <section aria-labelledby="papers" className="mt-14">
          <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
            <h2 id="papers" className="text-[1.9rem]">
              Your papers
            </h2>
            {library && <Today {...library.today} />}
          </div>
          {error && (
            <Problem alert className="mb-4">
              {error}
            </Problem>
          )}
          {!library && !error && (
            <div className="framed animate-pulse divide-y divide-line px-5 sm:px-7" role="status" aria-label="Loading">
              {[0, 1, 2].map((row) => (
                <div key={row} className="py-5">
                  <div className="h-5 w-3/5 rounded bg-line" />
                  <div className="mt-3 h-4 w-2/5 rounded bg-line" />
                </div>
              ))}
            </div>
          )}
          {library?.papers.length === 0 && (
            <p className="max-w-[62ch] border-t border-line pt-5 text-muted">
              Nothing here yet. Paste a link such as arxiv.org/abs/1706.03762 above, and its report will be kept here.
            </p>
          )}
          {!!library?.papers.length && (
            <ul className="framed divide-y divide-line px-5 sm:px-7">
              {library.papers.map((paper) => (
                <Row key={paper.id} paper={paper} onRemoved={() => load()} />
              ))}
            </ul>
          )}
        </section>
      </main>
    </>
  );
}
