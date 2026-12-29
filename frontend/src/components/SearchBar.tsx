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
      <label htmlFor="arxiv-search" className="mb-1.5 block text-sm font-semibold">
        Search arXiv
      </label>
      <div className="flex gap-2.5">
        <input
          id="arxiv-search"
          type="search"
          value={text}
          maxLength={300}
          onChange={(event) => setText(event.target.value)}
          placeholder="Topic, title, author or arXiv link"
          autoComplete="off"
          className="h-12.5 min-w-0 flex-1 rounded-md border border-edge bg-deep px-4 transition-colors placeholder:text-muted hover:border-accent"
        />
        <button type="submit" className="btn btn-primary h-12.5 max-sm:px-3.5">
          <Search size={18} aria-hidden />
          <span className="max-sm:sr-only">Search</span>
        </button>
      </div>
    </form>
  );
}
