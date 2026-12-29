import type { KeyboardEvent } from "react";

export interface Tab {
  id: string;
  label: string;
  /** Shown on narrow screens, where the full label doesn't fit. */
  shortLabel?: string;
  /** How many issues the tab holds. */
  count?: number;
}

/** Arrow keys move between tabs, as screen reader users expect. */
export function Tabs({ tabs, active, onChange }: { tabs: Tab[]; active: string; onChange: (id: string) => void }) {
  function move(event: KeyboardEvent<HTMLDivElement>) {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const index = tabs.findIndex((tab) => tab.id === active);
    const next = tabs[(index + step + tabs.length) % tabs.length];
    onChange(next.id);
    document.getElementById(`tab-${next.id}`)?.focus();
  }

  return (
    <div role="tablist" aria-label="Report" onKeyDown={move} className="flex gap-6 px-5 sm:gap-7 sm:px-6">
      {tabs.map((tab) => {
        const selected = tab.id === active;
        return (
          <button
            key={tab.id}
            id={`tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={`panel-${tab.id}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(tab.id)}
            className={`flex h-12 items-center gap-2 border-b-2 whitespace-nowrap transition-colors focus-visible:-outline-offset-3 ${
              selected ? "border-accent font-semibold" : "border-transparent text-muted hover:text-body"
            }`}
          >
            {tab.shortLabel ? (
              <>
                <span className="sm:hidden">{tab.shortLabel}</span>
                <span className="hidden sm:inline">{tab.label}</span>
              </>
            ) : (
              tab.label
            )}
            {tab.count !== undefined && (
              <span className="text-[13px] font-semibold text-coral tabular-nums">
                {tab.count}
                <span className="sr-only">{tab.count === 1 ? " issue" : " issues"}</span>
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
