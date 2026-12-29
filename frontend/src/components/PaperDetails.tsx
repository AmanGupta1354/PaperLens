import type { Report, Status } from "../api";
import { authorLine } from "./Result";

const pages = (count: number) => (count === 1 ? "1 page" : `${count} pages`);

/** Who wrote the paper, where it's from, how long it is and which AI model read it. */
export function PaperDetails({ paper, model }: { paper: Report | Status; model?: Report["model"] }) {
  const writtenBy = model && ` Written by ${model.provider} (${model.name}).`;
  if (paper.arxiv)
    return (
      <p className="mt-0.5 text-sm text-muted">
        {authorLine(paper.arxiv.authors)}.{" "}
        <a href={paper.arxiv.page_url} target="_blank" rel="noreferrer" className="link underline">
          {paper.filename}
        </a>
        , {paper.arxiv.year}
        {paper.page_count > 0 && `, ${pages(paper.page_count)}`}.{writtenBy}
      </p>
    );
  return (
    <p className="mt-0.5 text-sm text-muted">
      {/* Until the title is known, the heading already shows the file name. */}
      {paper.title && <span className="break-all">{paper.filename}, </span>}
      {pages(paper.page_count)}
      {model && "."}
      {writtenBy}
    </p>
  );
}
