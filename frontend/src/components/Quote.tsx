/** A line from the paper, highlighted, with its page number in the margin. */
export function Quote({ page, quote }: { page: number; quote: string }) {
  return (
    <div className="grid grid-cols-[3rem_1fr]">
      <span className="pt-0.5 text-sm font-semibold text-accent tabular-nums">
        <span aria-hidden>p. {page}</span>
        <span className="sr-only">Page {page}</span>
      </span>
      <blockquote className="max-w-[78ch] min-w-0 text-pretty font-paper leading-[1.7] break-words">
        <mark className="marker">{quote}</mark>
      </blockquote>
    </div>
  );
}
