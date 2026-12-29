import type { Report } from "../api";
import { FIELDS } from "./Overview";
import { reviewTitle, SEVERITIES } from "./Review";

/** Every part of the report with the pages it cites, or how many issues it holds. */
function outline({ overview, review, source }: Report) {
  const parts = [
    {
      tab: "overview",
      title: "Overview",
      entries: FIELDS.map(({ name, label }) => {
        const pages = [...new Set(overview[name].evidence.map(({ page }) => page))].sort((a, b) => a - b);
        return { id: `overview-${name}`, label, note: pages.length ? `p. ${pages.join(", ")}` : "", count: 0 };
      }),
    },
  ];
  if (review)
    parts.push({
      tab: "review",
      title: reviewTitle(source),
      entries: [
        ...(review.strengths?.length
          ? [{ id: "review-strengths", label: "Strengths", note: String(review.strengths.length), count: 0 }]
          : []),
        ...SEVERITIES.map(({ key, label }) => ({
          id: `review-${key}`,
          label,
          note: "",
          count: review.issues.filter((issue) => issue.severity === key).length,
        })).filter(({ count }) => count > 0),
        { id: "review-checked", label: "What was checked", note: "", count: 0 },
      ],
    });
  return parts;
}

export function Contents({ report, onOpen }: { report: Report; onOpen: (tab: string, id: string) => void }) {
  return (
    <nav aria-label="Contents" className="framed relative min-h-0 overflow-y-auto [--fill:var(--panel-deep)] max-lg:hidden">
      <h2 className="border-b border-line px-4 py-3 text-[1.35rem] leading-6">Contents</h2>
      {outline(report).map(({ tab, title, entries }) => (
        <div key={tab} className="pt-4 last:pb-4">
          <h3 className="px-4 pb-1 text-sm font-semibold">{title}</h3>
          <ul>
            {entries.map(({ id, label, note, count }) => (
              <li key={id}>
                <button
                  type="button"
                  onClick={() => onOpen(tab, id)}
                  className="flex min-h-9 w-full items-baseline justify-between gap-3 px-4 py-1.5 pl-7 text-left text-[15px] transition-colors hover:bg-panel hover:text-accent-strong focus-visible:-outline-offset-2"
                >
                  {label}
                  {note && <span className="text-[13px] text-accent tabular-nums">{note}</span>}
                  {count > 0 && (
                    <span className="text-[13px] font-semibold text-coral tabular-nums">
                      {count}
                      <span className="sr-only">{count === 1 ? " issue" : " issues"}</span>
                    </span>
                  )}
                </button>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}
