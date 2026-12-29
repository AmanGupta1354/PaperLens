import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError, getReport, getStatus, messageOf, type Report, type Status } from "../api";
import { HOME } from "../auth";
import { Header, navLink } from "../components/Header";
import { PageDeck } from "../components/PageDeck";
import { PaperDetails } from "../components/PaperDetails";
import { Problem } from "../components/Problem";
import { Progress } from "../components/Progress";
import { ReportView } from "../components/ReportView";

const POLL_MS = 1200;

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
        setError(messageOf(reason, "This report couldn't be loaded. Reload the page."));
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

/** The analysis while it runs, or after it stopped: the pages on the left, every step on the right. */
function Analyzing({ status, error }: { status: Status; error: string | null }) {
  const failed = status.status === "failed";
  const running = !failed && !error;
  return (
    <main
      id="main"
      className="grid items-start gap-x-[clamp(2rem,6vw,6rem)] gap-y-8 overflow-x-clip px-[var(--side)] pt-[clamp(1rem,4vh,3rem)] pb-12 lg:grid-cols-[minmax(0,1.45fr)_minmax(19rem,1fr)]"
    >
      <div className="min-w-0">
        <h1 className="text-[clamp(2.3rem,4.4vw,4rem)]">{failed ? "The analysis stopped" : "Going through the paper"}</h1>
        <p className="mt-3 font-paper text-lg leading-snug break-words">{status.title ?? status.filename}</p>
        <PaperDetails paper={status} />
        {failed && (
          <>
            <Problem alert className="mt-6 text-lg">
              {status.error ?? "This analysis failed. Start it again."}
            </Problem>
            <Link to={HOME} className="btn mt-6">
              Choose a paper
            </Link>
          </>
        )}
        {error && (
          <Problem alert className="mt-6 text-lg">
            {error}
          </Problem>
        )}
        {running && (
          <>
            <PageDeck pages={status.page_count} />
            <p className="mt-5 max-w-[60ch] text-sm text-muted">
              The report opens here when every step is done. You can close this page: the report is kept in your papers.
            </p>
          </>
        )}
      </div>
      <Progress status={status} />
    </main>
  );
}

export function ReportPage() {
  const { id = "" } = useParams();
  const { status, report, error } = useAnalysis(id);

  const name = report?.title ?? status?.title ?? status?.filename;
  useEffect(() => {
    document.title = name ? `${name} | PaperLens` : "PaperLens";
  }, [name]);

  if (report) return <ReportView report={report} />;
  return (
    <>
      <Header>
        <Link to={HOME} className={navLink}>
          New paper
        </Link>
      </Header>
      {status ? (
        <Analyzing status={status} error={error} />
      ) : (
        <main id="main" className="px-[var(--side)] py-[10vh]">
          {error ? (
            <>
              <h1 className="text-[2.6rem]">Can't open this report</h1>
              <Problem alert className="mt-4 text-lg">
                {error}
              </Problem>
              <Link to={HOME} className="btn mt-6">
                Go to your papers
              </Link>
            </>
          ) : (
            <div className="animate-pulse" role="status" aria-label="Loading">
              <div className="h-10 w-3/5 rounded bg-line" />
              <div className="mt-4 h-4 w-1/3 rounded bg-line" />
            </div>
          )}
        </main>
      )}
    </>
  );
}
