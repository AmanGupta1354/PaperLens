import type { ReactNode } from "react";

interface Props {
  id: string;
  title: string;
  /** One short line under the title. */
  note?: string;
  /** The colour of the square before the title. */
  mark?: string;
  children: ReactNode;
}

/** A part of the report that the contents list can jump to. Its title moves to the side when there's room. */
export function Section({ id, title, note, mark, children }: Props) {
  return (
    <section
      id={id}
      tabIndex={-1}
      className="grid scroll-mt-12 gap-x-8 gap-y-3 border-t border-line py-7 first:border-t-0 @2xl:grid-cols-[9rem_minmax(0,1fr)] lg:scroll-mt-0"
    >
      <div>
        <h2 className="flex items-center gap-2.5 text-2xl">
          {mark && <span aria-hidden className="size-2.5 shrink-0" style={{ background: mark }} />}
          {title}
        </h2>
        {note && <p className="mt-1 text-sm leading-snug text-muted">{note}</p>}
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}
