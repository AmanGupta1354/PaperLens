import { ArrowRight, LoaderCircle, Search } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { analyzeArxiv, messageOf } from "../api";
import { inputLook } from "./Form";
import { Problem } from "./Problem";

// The server checks the ID again and builds every address from it.
const ARXIV_PAPER =
  /^(?:arxiv:\s*|(?:https?:\/\/)?(?:www\.|export\.)?arxiv\.org\/(?:abs|pdf|html)\/)?(?:\d{4}\.\d{4,5}|[a-z]+(?:-[a-z]+)?(?:\.[a-z]{2})?\/\d{7})(?:v\d+)?(?:\.pdf)?\/?(?:[?#]\S*)?$/i;
const LINK = /^(?:https?:\/\/|www\.)\S+$/i;

/** One box for both: a link opens the paper at once, anything else searches arXiv. */
export function SearchBar({ initial = "" }: { initial?: string }) {
  const navigate = useNavigate();
  const [text, setText] = useState(initial);
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const query = text.trim();
  const isPaper = ARXIV_PAPER.test(query);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!query || opening) return;
    setError(null);
    if (!isPaper) {
      if (LINK.test(query)) setError("PaperLens only opens links to papers on arxiv.org. Download the PDF and upload it instead.");
      else navigate(`/search?q=${encodeURIComponent(query)}`);
      return;
    }
    setOpening(true);
    try {
      const { id } = await analyzeArxiv(query);
      navigate(`/report/${id}`);
    } catch (reason) {
      setError(messageOf(reason, "The paper couldn't be opened. Try again."));
      setOpening(false);
    }
  }

  const Icon = opening ? LoaderCircle : isPaper ? ArrowRight : Search;
  const action = opening ? "Opening" : isPaper ? "Open paper" : "Search";
  return (
    <form role="search" onSubmit={(event) => void submit(event)}>
      <label htmlFor="arxiv-search" className="mb-1.5 block text-sm font-semibold">
        Paste an arXiv link, or search arXiv
      </label>
      <div className="flex gap-2.5">
        <input
          id="arxiv-search"
          type="search"
          value={text}
          maxLength={300}
          onChange={(event) => setText(event.target.value)}
          placeholder="Link, topic, title or author"
          autoComplete="off"
          className={`${inputLook} flex-1 border-edge`}
        />
        <button type="submit" disabled={opening} className="btn btn-primary h-12.5 max-sm:px-3.5">
          <Icon size={18} className={opening ? "animate-spin" : ""} aria-hidden />
          <span className="max-sm:sr-only">{action}</span>
        </button>
      </div>
      <div aria-live="polite">
        {error && <Problem className="mt-3 text-[15px]">{error}</Problem>}
        {opening && <p className="mt-3 text-sm text-muted">Asking arXiv for the paper. It can take up to 20 seconds to answer.</p>}
      </div>
    </form>
  );
}
