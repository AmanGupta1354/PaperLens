import { CircleAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import { ApiError, getReport, getStatus, type Report, type Status } from "../api";
import { Chat } from "../components/Chat";
import { Header } from "../components/Header";
import { Overview } from "../components/Overview";
import { Progress } from "../components/Progress";
import { authorLine } from "../components/Result";
import { Review, reviewTitle } from "../components/Review";
import { Tabs } from "../components/Tabs";

const POLL_MS = 1200;
const TAB_IDS = ["overview", "review", "chat"];
const tabsFor = (report: Report) => [
  { id: "overview", label: "Overview" },
  { id: "review", label: reviewTitle(report.source), shortLabel: "Review" },
  { id: "chat", label: "Chat" },
];
const pages = (count: number) => (count === 1 ? "1 page" : `${count} pages`);

/** Follows one analysis until it's finished, then loads its report. */
function useAnalysis(id: string) {
  const [status, setStatus] = useState<Status | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    setStatus(null);
    setReport(null);
    setError(null);

    async function poll() {
      let again = true;
      try {
        const next = await getStatus(id, controller.signal);
        setStatus(next);
        setError(null);
        if (next.status === "done") setReport(await getReport(id, controller.signal));
        again = next.status === "queued" || next.status === "running";
      } catch (reason) {
        if (controller.signal.aborted) return;
        // Keep trying when only the connection failed: the analysis is still running.
        again = reason instanceof ApiError && reason.status === 0;
        setError(reason instanceof ApiError ? reason.message : "This report couldn't be loaded. Reload the page.");
      }
      if (again && !controller.signal.aborted) timer = window.setTimeout(poll, POLL_MS);
    }
    void poll();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [id]);

  return { status, report, error };
}

function Details({ status, report }: { status: Status | null; report: Report | null }) {
  const paper = (report ?? status)!;
  const writtenBy = report && ` Written by ${report.model.provider} (${report.model.name}).`;
  if (paper.arxiv)
    return (
      <div className="mt-3 text-[15px] leading-relaxed text-muted">
        <p className="max-w-[80ch]">{authorLine(paper.arxiv.authors)}</p>
        <p>
          <a
            href={paper.arxiv.page_url}
            target="_blank"
            rel="noreferrer"
            className="font-medium text-teal underline underline-offset-4"
          >
            {paper.filename}
          </a>
          , {paper.arxiv.year}
          {paper.page_count > 0 && `, ${pages(paper.page_count)}`}.{writtenBy}
        </p>
      </div>
    );
  return (
    <p className="mt-3 text-[15px] text-muted">
      {/* Until the title is known, the heading already shows the file name. */}
      {paper.title && <span className="break-all">{paper.filename}, </span>}
      {pages(paper.page_count)}
      {report && "."}
      {writtenBy}
    </p>
  );
}

function Problem({ children }: { children: string }) {
  return (
    <p role="alert" className="mt-8 flex max-w-2xl gap-3 text-lg leading-relaxed text-alert">
      <CircleAlert size={22} className="mt-1 shrink-0" aria-hidden />
      {children}
    </p>
  );
}

export function ReportPage() {
  const { id = "" } = useParams();
  const { status, report, error } = useAnalysis(id);
  const [search, setSearch] = useSearchParams();
  const tab = TAB_IDS.find((item) => item === search.get("tab")) ?? "overview";

  const name = report?.title ?? status?.title ?? status?.filename;
  const failed = status?.status === "failed";
  useEffect(() => {
    document.title = name ? `${name} | PaperLens` : "PaperLens";
  }, [name]);

  return (
    <>
      <Header>
        <Link
          to="/"
          className="inline-flex h-10 items-center rounded-md border border-ink px-4 font-semibold text-ink transition-colors hover:bg-ink hover:text-white"
        >
          New paper
        </Link>
      </Header>
      <main className={`mx-auto max-w-5xl px-5 pt-12 sm:px-8 sm:pt-16 ${report && tab === "chat" ? "" : "pb-24"}`}>
        {name && (
          <>
            <h1 className="max-w-[34ch] font-paper text-3xl leading-tight font-semibold break-words sm:text-[2.5rem]">
              {name}
            </h1>
            <Details status={status} report={report} />
          </>
        )}

        {report ? (
          <>
            <Tabs
              tabs={tabsFor(report)}
              active={tab}
              onChange={(next) => setSearch(next === "overview" ? {} : { tab: next }, { replace: true })}
            />
            <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
              {tab === "chat" ? (
                <Chat id={id} />
              ) : tab === "review" ? (
                <Review review={report.review} source={report.source} />
              ) : (
                <>
                  {report.model.shortened && (
                    <p className="mt-8 max-w-[70ch] border-l-4 border-marker pl-4 text-[15px] leading-relaxed">
                      This paper is too long for {report.model.provider}'s limits, so the overview is based on parts of
                      each section. Details may be missing.
                    </p>
                  )}
                  <Overview report={report} />
                </>
              )}
            </div>
          </>
        ) : status ? (
          <>
            {!failed && !error && (
              <p className="mt-8 text-lg text-body">
                {status.source === "arxiv"
                  ? "Analysing this paper. You can close this page and come back to the same address later."
                  : "Analysing your paper. You can close this page and come back to it in this browser."}
              </p>
            )}
            {failed && <Problem>{status.error ?? "This analysis failed. Start it again."}</Problem>}
            {error && <Problem>{error}</Problem>}
            <Progress status={status} />
          </>
        ) : error ? (
          <>
            <h1 className="text-3xl font-semibold tracking-tight text-ink">Can't open this report</h1>
            <Problem>{error}</Problem>
          </>
        ) : (
          <div className="animate-pulse" role="status" aria-label="Loading">
            <div className="h-10 w-3/4 rounded bg-desk" />
            <div className="mt-4 h-4 w-1/3 rounded bg-desk" />
          </div>
        )}
      </main>
    </>
  );
}
