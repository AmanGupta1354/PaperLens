import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";

import { ApiError, getUser, onSignedOut, type User } from "./api";
import { Header } from "./components/Header";
import { Problem } from "./components/Problem";

interface Auth {
  /** undefined while it's being looked up, null when nobody is signed in. */
  user: User | null | undefined;
  /** Set when the server couldn't say who is signed in. */
  error: string | null;
  setUser: (user: User | null) => void;
  retry: () => void;
}

const AuthContext = createContext<Auth | null>(null);

export function useAuth() {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth needs AuthProvider");
  return auth;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    getUser(controller.signal)
      .then((answer) => setUser(answer.user))
      .catch((reason) => {
        if (!controller.signal.aborted)
          setError(reason instanceof ApiError ? reason.message : "PaperLens couldn't check who is signed in.");
      });
    return () => controller.abort();
  }, [attempt]);

  // Any request can find out that the sign-in ended, for example after a password change elsewhere.
  useEffect(() => onSignedOut(() => setUser(null)), []);

  // Signing in or out in another tab changes this one too. For another account, nothing on this page fits any more.
  const email = useRef<string | undefined>(undefined);
  email.current = user?.email;
  useEffect(() => {
    const look = () => {
      if (document.visibilityState === "visible")
        getUser()
          .then((answer) => {
            if (email.current && answer.user && answer.user.email !== email.current) window.location.reload();
            else setUser(answer.user);
          })
          .catch(() => {});
    };
    document.addEventListener("visibilitychange", look);
    return () => document.removeEventListener("visibilitychange", look);
  }, []);

  const auth = useMemo(() => ({ user, error, setUser, retry: () => setAttempt((count) => count + 1) }), [user, error]);
  return <AuthContext value={auth}>{children}</AuthContext>;
}

export const HOME = "/papers";

/** Where to go after signing in. Only addresses inside PaperLens are accepted. */
export function nextPage(search: string) {
  const next = new URLSearchParams(search).get("next");
  if (!next) return HOME;
  try {
    const url = new URL(next, window.location.origin);
    return url.origin === window.location.origin && next.startsWith("/") ? url.pathname + url.search : HOME;
  } catch {
    return HOME;
  }
}

/** Pages that need someone signed in, with a confirmed email address. */
export function Private() {
  const { user, error, retry } = useAuth();
  const { pathname, search } = useLocation();

  if (user === undefined)
    return (
      <>
        <Header />
        <main id="main" className="px-[var(--side)] py-[10vh]">
          {error ? (
            <>
              <h1 className="text-[2.6rem]">PaperLens isn't answering</h1>
              <Problem alert className="mt-4 text-lg">
                {error}
              </Problem>
              <button type="button" onClick={retry} className="btn mt-6">
                Try again
              </button>
            </>
          ) : (
            <div className="animate-pulse" role="status" aria-label="Loading">
              <div className="h-10 w-3/5 rounded bg-line" />
              <div className="mt-4 h-4 w-1/3 rounded bg-line" />
            </div>
          )}
        </main>
      </>
    );
  if (user === null) return <Navigate to={`/sign-in?next=${encodeURIComponent(pathname + search)}`} replace />;
  if (!user.confirmed) return <Navigate to="/confirm-email" replace />;
  return <Outlet />;
}
