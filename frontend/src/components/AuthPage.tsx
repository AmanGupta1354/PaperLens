import { useEffect, type ReactNode } from "react";

import { Header } from "./Header";
import { Layers } from "./Layers";

/** The form on the left and, where there's room, the same picture as on the start page. */
export function AuthPage({ title, intro, children }: { title: string; intro?: ReactNode; children?: ReactNode }) {
  useEffect(() => {
    document.title = `${title} | PaperLens`;
  }, [title]);
  return (
    <div className="flex min-h-dvh flex-col">
      <Header />
      <main
        id="main"
        className="grid flex-1 grid-cols-1 items-center gap-x-[clamp(1rem,4vw,4rem)] overflow-x-clip px-[var(--side)] pt-4 pb-14 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.02fr)]"
      >
        <div className="mx-auto w-full max-w-[27rem]">
          <h1 className="text-[clamp(2.2rem,3.2vw,2.75rem)]">{title}</h1>
          {intro && <div className="mt-3 text-muted">{intro}</div>}
          {children}
        </div>
        <div className="max-lg:hidden">
          <Layers />
        </div>
      </main>
    </div>
  );
}
