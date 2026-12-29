import { ArrowUp, LoaderCircle, SearchX } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { ApiError, askQuestion, getChat, type ChatAnswer, type Exchange, type Statement } from "../api";
import { Problem } from "./Problem";
import { Quote } from "./Quote";

const SUGGESTIONS = [
  "What is new about this method?",
  "What do the authors compare it with?",
  "What do the authors say should come next?",
];
const MAX_QUESTION = 1000;
const SLOW_AFTER_MS = 8000;
/** The margin keeps an answer clear of the question box, which covers the bottom of the page on narrow screens. */
const EXCHANGE = "scroll-mb-40 py-5 lg:scroll-mb-4";

function StatementView({ statement }: { statement: Statement }) {
  const [open, setOpen] = useState<number | null>(null);
  const quotes = useRef<HTMLDivElement>(null);
  const pages = [...new Set(statement.evidence.map((item) => item.page))].sort((a, b) => a - b);

  // Keep an opened quote clear of the question box.
  useEffect(() => {
    if (open !== null) quotes.current?.scrollIntoView({ block: "nearest" });
  }, [open]);

  return (
    <div>
      <p className="max-w-[68ch] leading-[1.65]">
        {statement.text}
        {pages.map((page) => (
          <button
            key={page}
            type="button"
            aria-expanded={open === page}
            aria-label={`Page ${page}, show the quoted line`}
            onClick={() => setOpen(open === page ? null : page)}
            className={`relative ml-1.5 rounded border px-1.5 text-[13px] font-semibold whitespace-nowrap tabular-nums transition-colors after:absolute after:-inset-x-1 after:-inset-y-2 ${
              open === page ? "gilded" : "border-edge text-accent hover:border-accent"
            }`}
          >
            p. {page}
          </button>
        ))}
      </p>
      {open !== null && (
        <div ref={quotes} className="mt-3 scroll-mb-40 space-y-3 lg:scroll-mb-4">
          {statement.evidence
            .filter((item) => item.page === open)
            .map((item) => (
              <Quote key={item.quote} {...item} />
            ))}
        </div>
      )}
    </div>
  );
}

function noAnswer(answer: ChatAnswer) {
  if (answer.outcome === "off_topic")
    return "This doesn't look like something the paper covers. Try asking about its method, data or results.";
  if (answer.outcome === "unconfirmed")
    return "There may be an answer, but no quote for it could be confirmed, so it isn't shown. Try a more specific question.";
  if (answer.read === "whole") return "The paper doesn't answer this. All of its text was checked, apart from the reference list.";
  return `No answer turned up in the parts that fit ${answer.provider}'s limits. The rest of the paper may cover it.`;
}

function AnswerView({ answer }: { answer: ChatAnswer }) {
  if (answer.outcome !== "answered")
    return (
      <p className="flex max-w-[68ch] gap-2.5 leading-[1.65] text-muted">
        <SearchX size={19} className="mt-1 shrink-0" aria-hidden />
        {noAnswer(answer)}
      </p>
    );
  return (
    <div className="space-y-3.5">
      {answer.statements.map((statement) => (
        <StatementView key={statement.text} statement={statement} />
      ))}
      {answer.removed > 0 && (
        <p className="text-sm text-muted">
          {answer.removed === 1 ? "1 point was" : `${answer.removed} points were`} left out because no quote for{" "}
          {answer.removed === 1 ? "it" : "them"} could be confirmed.
        </p>
      )}
    </div>
  );
}

function Waiting() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => window.clearTimeout(timer);
  }, []);
  return (
    <p className="flex items-center gap-2.5 text-muted">
      <LoaderCircle size={17} className="shrink-0 animate-spin" aria-hidden />
      {slow ? "Still looking. Reading the whole paper can take up to a minute." : "Searching the paper"}
    </p>
  );
}

export function Chat({ id }: { id: string }) {
  const [exchanges, setExchanges] = useState<Exchange[] | null>(null);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [failed, setFailed] = useState<{ question: string; message: string } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const latest = useRef<HTMLLIElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const asked = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    getChat(id, controller.signal)
      .then(({ messages }) => setExchanges(messages))
      .catch((error) => {
        if (!controller.signal.aborted) setLoadError(error.message);
      });
    return () => controller.abort();
  }, [id]);

  // Follow new questions and answers, but don't move the page when old ones load.
  useEffect(() => {
    if (asked.current) latest.current?.scrollIntoView({ block: "nearest" });
  }, [exchanges, pending, failed]);

  async function ask(text: string) {
    const question = text.trim();
    if (!question || pending) return;
    asked.current = true;
    setDraft("");
    setFailed(null);
    setPending(question);
    try {
      const exchange = await askQuestion(id, question);
      setExchanges((before) => [...(before ?? []), exchange]);
    } catch (error) {
      setFailed({
        question,
        message: error instanceof ApiError ? error.message : "The question couldn't be sent. Try again.",
      });
    }
    setPending(null);
    field.current?.focus();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void ask(draft);
  }

  function keyDown(event: KeyboardEvent) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void ask(draft);
    }
  }

  const empty = exchanges?.length === 0 && !pending && !failed;
  const current = pending ?? failed?.question;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <h2 className="border-b border-line px-5 py-3 sm:px-6 xl:px-5 text-[1.35rem] leading-6 max-lg:sr-only">Ask this paper</h2>
      <div className="relative min-h-0 flex-1 px-5 sm:px-6 lg:overflow-y-auto xl:px-5">
        {loadError && (
          <Problem alert className="py-5">
            {loadError}
          </Problem>
        )}

        {empty && (
          <div className="py-5">
            <p className="max-w-[62ch] leading-relaxed text-muted">
              Answers come only from the paper, with the page for each point. If the paper doesn't cover your question,
              you'll be told so.
            </p>
            <ul className="mt-3">
              {SUGGESTIONS.map((suggestion) => (
                <li key={suggestion}>
                  <button type="button" onClick={() => void ask(suggestion)} className="link min-h-11 text-left">
                    {suggestion}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        <ol aria-live="polite" className="divide-y divide-line">
          {exchanges?.map((exchange, index) => (
            <li key={exchange.id} ref={!current && index === exchanges.length - 1 ? latest : null} className={EXCHANGE}>
              <h3 className="mb-2.5 max-w-[60ch] leading-snug font-semibold break-words">{exchange.question}</h3>
              <AnswerView answer={exchange.answer} />
            </li>
          ))}
          {current && (
            <li ref={latest} className={EXCHANGE}>
              <h3 className="mb-2.5 max-w-[60ch] leading-snug font-semibold break-words">{current}</h3>
              {pending ? (
                <Waiting />
              ) : (
                <Problem>
                  {failed!.message}{" "}
                  <button type="button" onClick={() => void ask(failed!.question)} className="font-semibold underline underline-offset-4">
                    Ask again
                  </button>
                </Problem>
              )}
            </li>
          )}
        </ol>
      </div>

      <form onSubmit={submit} className="sticky bottom-0 rounded-b-[9px] border-t border-line bg-[var(--fill)] px-5 pt-3.5 pb-4 sm:px-6 xl:px-5">
        <label htmlFor="question" className="sr-only">
          Your question
        </label>
        <div className="flex items-end gap-1.5 rounded-md border border-edge bg-panel p-1.5 transition-colors focus-within:border-accent focus-within:outline focus-within:outline-accent">
          <textarea
            id="question"
            ref={field}
            rows={1}
            value={draft}
            maxLength={MAX_QUESTION}
            placeholder="Ask about this paper"
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={keyDown}
            className="field-sizing-content max-h-36 min-h-11 min-w-0 flex-1 resize-none px-2 py-2.5 leading-normal placeholder:text-muted focus-visible:outline-none"
          />
          <button
            type="submit"
            disabled={!draft.trim() || pending !== null}
            aria-label="Ask"
            title="Ask"
            className="btn btn-primary size-11 rounded p-0"
          >
            <ArrowUp size={18} aria-hidden />
          </button>
        </div>
        <p className="mt-2 text-[13px] text-muted">Select a page number in an answer to see the line it came from.</p>
      </form>
    </div>
  );
}
