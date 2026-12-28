import { CircleAlert, LoaderCircle, SearchX, SendHorizontal } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { ApiError, askQuestion, getChat, type ChatAnswer, type Exchange, type Statement } from "../api";
import { Quote } from "./Quote";

const SUGGESTIONS = [
  "What is new about this method?",
  "What do the authors compare it with?",
  "What do the authors say should come next?",
];
const MAX_QUESTION = 1000;
const SLOW_AFTER_MS = 8000;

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
      <p className="max-w-[68ch] text-[17px] leading-[1.65]">
        {statement.text}
        {pages.map((page) => (
          <button
            key={page}
            type="button"
            aria-expanded={open === page}
            aria-label={`Page ${page}, show the quoted line`}
            onClick={() => setOpen(open === page ? null : page)}
            className={`relative ml-1.5 rounded-[4px] after:absolute after:-inset-x-1 after:-inset-y-2 px-1.5 py-0.5 text-[15px] font-semibold whitespace-nowrap text-ink tabular-nums transition-colors ${
              open === page ? "bg-marker" : "bg-marker/45 hover:bg-marker"
            }`}
          >
            p. {page}
          </button>
        ))}
      </p>
      {open !== null && (
        <div ref={quotes} className="mt-3 scroll-mb-40 space-y-3">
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
      <p className="flex max-w-[68ch] gap-3 text-[17px] leading-[1.65] text-muted">
        <SearchX size={21} className="mt-1 shrink-0" aria-hidden />
        {noAnswer(answer)}
      </p>
    );
  return (
    <div className="space-y-4">
      {answer.statements.map((statement) => (
        <StatementView key={statement.text} statement={statement} />
      ))}
      {answer.removed > 0 && (
        <p className="text-[15px] text-muted">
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
    <p className="flex items-center gap-3 text-[17px] text-muted">
      <LoaderCircle size={20} className="shrink-0 animate-spin" aria-hidden />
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
    <div>
      {loadError && (
        <p role="alert" className="mt-8 text-[17px] text-alert">
          {loadError}
        </p>
      )}

      {empty && (
        <div className="pt-10 pb-6">
          <h2 className="text-2xl font-semibold tracking-tight text-ink">Ask about this paper</h2>
          <p className="mt-2 max-w-[62ch] text-[17px] leading-relaxed text-muted">
            Answers come only from the paper, with the page for each point. If the paper doesn't cover your question,
            you'll be told so.
          </p>
          <ul className="mt-6 space-y-1">
            {SUGGESTIONS.map((suggestion) => (
              <li key={suggestion}>
                <button
                  type="button"
                  onClick={() => void ask(suggestion)}
                  className="min-h-11 text-left text-[17px] font-medium text-teal underline decoration-teal/35 decoration-2 underline-offset-[6px] transition-colors hover:decoration-teal"
                >
                  {suggestion}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <ol aria-live="polite">
        {exchanges?.map((exchange, index) => (
          <li
            key={exchange.id}
            ref={!current && index === exchanges.length - 1 ? latest : null}
            className="scroll-mb-44 border-b border-rule py-8 last:border-b-0"
          >
            <h2 className="mb-4 max-w-[60ch] text-xl leading-snug font-semibold break-words text-ink">
              {exchange.question}
            </h2>
            <AnswerView answer={exchange.answer} />
          </li>
        ))}
        {current && (
          <li ref={latest} className="scroll-mb-44 py-8">
            <h2 className="mb-4 max-w-[60ch] text-xl leading-snug font-semibold break-words text-ink">{current}</h2>
            {pending ? (
              <Waiting />
            ) : (
              <div className="flex max-w-[68ch] gap-3 text-[17px] leading-relaxed text-alert">
                <CircleAlert size={21} className="mt-1 shrink-0" aria-hidden />
                <p>
                  {failed!.message}{" "}
                  <button
                    type="button"
                    onClick={() => void ask(failed!.question)}
                    className="font-semibold underline underline-offset-4"
                  >
                    Ask again
                  </button>
                </p>
              </div>
            )}
          </li>
        )}
      </ol>

      <form onSubmit={submit} className="sticky bottom-0 border-t border-rule bg-white pt-4 pb-6">
        <div className="flex items-end gap-3">
          <label htmlFor="question" className="sr-only">
            Your question
          </label>
          <textarea
            id="question"
            ref={field}
            rows={1}
            value={draft}
            maxLength={MAX_QUESTION}
            placeholder="Ask about this paper"
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={keyDown}
            className="field-sizing-content max-h-40 min-h-12 min-w-0 flex-1 resize-none rounded-md border border-rule-strong px-4 py-[11px] text-[17px] leading-snug placeholder:text-muted"
          />
          <button
            type="submit"
            disabled={!draft.trim() || pending !== null}
            className="inline-flex h-12 shrink-0 items-center gap-2 rounded-md bg-ink px-5 font-semibold text-white transition-colors hover:bg-ink-deep active:translate-y-px disabled:bg-muted/60"
          >
            <SendHorizontal size={18} aria-hidden />
            Ask
          </button>
        </div>
        <p className="mt-2.5 text-sm text-muted">Select a page number in an answer to see the line it came from.</p>
      </form>
    </div>
  );
}
