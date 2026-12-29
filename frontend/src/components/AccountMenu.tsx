import { CircleUserRound } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { signOut } from "../api";
import { HOME, useAuth } from "../auth";

/** A full reload, so nothing from the account stays in the page's memory. */
export async function leave() {
  await signOut();
  window.location.assign("/");
}

const row = "flex min-h-11 w-full items-center px-4 text-left transition-colors hover:text-accent-strong";

export function AccountMenu() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const outside = (event: Event) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  if (!user) return null;
  return (
    <div ref={box} className="relative">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-label="Account"
        onClick={() => setOpen(!open)}
        className="grid size-11 place-items-center rounded-full transition-colors hover:text-accent-strong"
      >
        <CircleUserRound size={24} aria-hidden />
      </button>
      {open && (
        <div className="framed absolute top-full right-0 z-30 mt-1.5 w-64 max-w-[calc(100vw-2rem)]">
          <p className="border-b border-line px-4 py-3 text-sm break-words text-muted">{user.email}</p>
          <ul className="py-1.5">
            {user.confirmed && (
              <>
                <li>
                  <Link to={HOME} className={row}>
                    Your papers
                  </Link>
                </li>
                <li>
                  <Link to="/account" className={row}>
                    Account
                  </Link>
                </li>
              </>
            )}
            <li>
              <button type="button" className={row} onClick={() => void leave().catch(() => setFailed(true))}>
                Sign out
              </button>
            </li>
          </ul>
          {failed && (
            <p role="alert" className="border-t border-line px-4 py-3 text-sm text-coral">
              Signing out didn't work. Try again.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
