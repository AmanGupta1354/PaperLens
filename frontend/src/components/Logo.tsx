import { Link } from "react-router-dom";

import { HOME, useAuth } from "../auth";

/** A lens over three lines of a page, with the middle one marked. public/favicon.svg is the same drawing in gold. */
/** `small` leaves only the drawing on phones, where a page needs the room. */
export function Logo({ small = false }: { small?: boolean }) {
  const { user } = useAuth();
  return (
    <Link to={user ? HOME : "/"} className="inline-flex min-h-11 shrink-0 items-center gap-2.5 text-lg font-semibold">
      <svg aria-hidden viewBox="0 0 32 32" width="28" height="28" fill="none" strokeLinecap="round">
        <path d="M21.5 21.5l7 7" stroke="var(--edge)" strokeWidth="4" />
        <circle cx="14" cy="14" r="11" fill="var(--panel-deep)" stroke="var(--accent)" strokeWidth="2.6" />
        <path d="M8.5 10h8M8.5 18.6h6.5" stroke="var(--edge)" strokeWidth="1.8" />
        <path d="M7.6 14.3h12.8" stroke="var(--accent-strong)" strokeWidth="3.4" />
      </svg>
      <span className={small ? "max-sm:sr-only" : undefined}>PaperLens</span>
    </Link>
  );
}
