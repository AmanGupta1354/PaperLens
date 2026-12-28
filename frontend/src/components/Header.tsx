import type { ReactNode } from "react";
import { Link } from "react-router-dom";

export function Header({ children }: { children?: ReactNode }) {
  return (
    <header className="border-b border-rule">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-5 sm:px-8">
        <Link to="/" className="flex items-center gap-2.5 text-lg font-semibold tracking-tight text-ink">
          <img src="/favicon.svg" alt="" width={26} height={26} />
          PaperLens
        </Link>
        <nav className="flex items-center gap-1 text-[15px] font-medium sm:gap-3">{children}</nav>
      </div>
    </header>
  );
}
