import { ArrowRight, CircleAlert, Download, LoaderCircle } from "lucide-react";
import { useLayoutEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { analyzeArxiv, ApiError, type SearchResult } from "../api";

const NAMES_SHOWN = 4;

export function authorLine(authors: string[]) {
  const hidden = authors.length - NAMES_SHOWN;
  // "and 1 other" takes as much room as the name itself.
  if (hidden <= 1) return authors.join(", ");
  return `${authors.slice(0, NAMES_SHOWN).join(", ")} and ${hidden} others`;
}

function Abstract({ text }: { text: string }) {
  const paragraph = useRef<HTMLParagraphElement>(null);
  const [open, setOpen] = useState(false);
  const [cut, setCut] = useState(false);

  useLayoutEffect(() => {
    const element = paragraph.current;
    if (!element) return;
    const measure = () => setCut((before) => before || element.scrollHeight > element.clientHeight + 1);
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  return (
    <>
      <p ref={paragraph} className={`mt-3 max-w-[75ch] font-paper text-[16.5px] leading-[1.65] ${open ? "" : "line-clamp-3"}`}>
        {text}
      </p>
      {cut && (
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="-ml-1 px-1 py-2 text-[15px] font-semibold text-teal underline-offset-4 hover:underline"
        >
          {open ? "Show less" : "Read the full abstract"}
        </button>
      )}
    </>
  );
}

/** One line of a bibliography, with the year in the margin. */
export function Result({ paper }: { paper: SearchResult }) {
  const navigate = useNavigate();
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send() {
    setSending(true);
    setError(null);
    try {
      const { id } = await analyzeArxiv(`${paper.id}v${paper.version}`);
      navigate(`/report/${id}`);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "The paper couldn't be sent. Try again.");
      setSending(false);
    }
  }

  return (
    <li className="grid gap-x-8 gap-y-1 border-t border-rule py-8 md:grid-cols-[4rem_1fr]">
      <p className="text-[17px] font-semibold text-teal tabular-nums md:pt-0.5">
        <span className="sr-only">Published in </span>
        {paper.year}
      </p>
      <article className="min-w-0">
        <h2 className="max-w-[52ch] font-paper text-[1.35rem] leading-snug font-semibold break-words text-ink">{paper.title}</h2>
        <p className="mt-1.5 max-w-[75ch] text-[15px] text-muted">{authorLine(paper.authors)}</p>
        <Abstract text={paper.abstract} />
        <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-3">
          <button
            type="button"
            disabled={sending}
            onClick={send}
            className="inline-flex h-11 items-center gap-2 rounded-md bg-ink px-5 font-semibold text-white transition-colors hover:bg-ink-deep active:translate-y-px disabled:opacity-80"
          >
            {sending ? "Sending" : "Send to Agent"}
            {sending ? <LoaderCircle size={18} className="animate-spin" aria-hidden /> : <ArrowRight size={18} aria-hidden />}
            <span className="sr-only">: {paper.title}</span>
          </button>
          <a
            href={paper.pdf_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-11 items-center gap-2 rounded-md border border-rule-strong px-5 font-semibold text-ink transition-colors hover:border-ink"
          >
            <Download size={18} aria-hidden />
            Download PDF
            <span className="sr-only">: {paper.title}, opens arXiv in a new tab</span>
          </a>
          <a
            href={paper.page_url}
            target="_blank"
            rel="noreferrer"
            className="px-1 py-2 text-[15px] text-muted underline-offset-4 hover:text-ink hover:underline"
          >
            arXiv:{paper.id}v{paper.version}
          </a>
        </div>
        <div aria-live="polite">
          {error && (
            <p className="mt-3 flex gap-2.5 text-[15px] leading-snug font-medium text-alert">
              <CircleAlert size={20} className="shrink-0" aria-hidden />
              {error}
            </p>
          )}
        </div>
      </article>
    </li>
  );
}
