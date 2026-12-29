import { ArrowRight, Download, LoaderCircle } from "lucide-react";
import { useLayoutEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { analyzeArxiv, ApiError, type SearchResult } from "../api";
import { Problem } from "./Problem";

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
      <p ref={paragraph} className={`mt-3 max-w-[82ch] font-paper leading-[1.65] ${open ? "" : "line-clamp-3"}`}>
        {text}
      </p>
      {cut && (
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="link py-2 text-sm"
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
    <li className="grid gap-x-8 gap-y-1 py-7 md:grid-cols-[4.5rem_1fr]">
      <p className="font-heading text-[1.6rem] leading-tight text-accent">
        <span className="sr-only">Published in </span>
        {paper.year}
      </p>
      <article className="min-w-0">
        <h2 className="max-w-[60ch] font-paper text-[1.35rem] leading-snug font-semibold break-words">{paper.title}</h2>
        <p className="mt-1.5 max-w-[75ch] text-sm text-muted">{authorLine(paper.authors)}</p>
        <Abstract text={paper.abstract} />
        <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-3">
          <button
            type="button"
            disabled={sending}
            onClick={send}
            className="btn btn-primary"
          >
            {sending ? "Sending" : "Send to Agent"}
            {sending ? <LoaderCircle size={18} className="animate-spin" aria-hidden /> : <ArrowRight size={18} aria-hidden />}
            <span className="sr-only">: {paper.title}</span>
          </button>
          <a
            href={paper.pdf_url}
            target="_blank"
            rel="noreferrer"
            className="btn"
          >
            <Download size={18} aria-hidden />
            Download PDF
            <span className="sr-only">: {paper.title}, opens arXiv in a new tab</span>
          </a>
          <a
            href={paper.page_url}
            target="_blank"
            rel="noreferrer"
            className="px-1 py-2 text-sm text-muted underline-offset-4 hover:text-accent-strong hover:underline"
          >
            arXiv:{paper.id}v{paper.version}
          </a>
        </div>
        <div aria-live="polite">
          {error && <Problem className="mt-3 text-[15px]">{error}</Problem>}
        </div>
      </article>
    </li>
  );
}
