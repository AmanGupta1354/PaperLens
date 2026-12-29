import { Search } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

export function SearchBar({ initial = "" }: { initial?: string }) {
  const navigate = useNavigate();
  const [text, setText] = useState(initial);

  function submit(event: FormEvent) {
    event.preventDefault();
    const query = text.trim();
    if (query) navigate(`/search?q=${encodeURIComponent(query)}`);
  }

  return (
    <form role="search" onSubmit={submit}>
      <label htmlFor="arxiv-search" className="mb-2 block text-[15px] font-semibold text-ink">
        Search arXiv
      </label>
      <div className="flex h-13 rounded-lg border border-rule-strong bg-white transition-colors focus-within:border-ink focus-within:ring-2 focus-within:ring-ink/15">
        <input
          id="arxiv-search"
          type="search"
          value={text}
          maxLength={300}
          onChange={(event) => setText(event.target.value)}
          placeholder="Topic, title, author or arXiv link"
          autoComplete="off"
          className="min-w-0 flex-1 rounded-l-lg bg-transparent px-4 text-[17px] placeholder:text-muted focus-visible:outline-none"
        />
        <button
          type="submit"
          className="m-1 inline-flex shrink-0 items-center gap-2 rounded-md bg-ink px-4 text-base font-semibold text-white transition-colors hover:bg-ink-deep active:translate-y-px sm:px-5"
        >
          <Search size={19} aria-hidden />
          Search
        </button>
      </div>
    </form>
  );
}
