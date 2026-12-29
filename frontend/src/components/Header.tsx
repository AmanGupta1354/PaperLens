import type { ReactNode } from "react";

import { AccountMenu } from "./AccountMenu";
import { Logo } from "./Logo";
import { ThemeSwitch } from "./ThemeSwitch";

/** On phones the links get a row of their own below the logo, the account and the switch. */
export function Header({ children }: { children?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-center gap-x-4 px-[var(--side)] py-3">
      <Logo />
      {children && (
        <nav
          aria-label="Main"
          className="ml-auto flex items-center gap-x-[clamp(1.25rem,3vw,2.2rem)] max-sm:order-1 max-sm:ml-0 max-sm:w-full max-sm:text-[15px]"
        >
          {children}
        </nav>
      )}
      <div className={`flex items-center gap-x-3 ${children ? "max-sm:ml-auto sm:ml-3" : "ml-auto"}`}>
        <AccountMenu />
        <ThemeSwitch />
      </div>
    </header>
  );
}

export const navLink = "inline-flex min-h-11 items-center whitespace-nowrap transition-colors hover:text-accent-strong";
