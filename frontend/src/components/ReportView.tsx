import { Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import type { Report } from "../api";
import { HOME } from "../auth";
import { AccountMenu } from "./AccountMenu";
import { useMedia } from "../useMedia";
import { Chat } from "./Chat";
import { Contents } from "./Contents";
import { Logo } from "./Logo";
import { Overview } from "./Overview";
import { PaperDetails } from "./PaperDetails";
import { Review, reviewTitle, type Shown } from "./Review";
import { Tabs, type Tab } from "./Tabs";
import { ThemeSwitch } from "./ThemeSwitch";

/** The finished report. On a wide screen its panels scroll on their own, with the contents on the left and the chat on
 *  the right. With less room the chat is a tab, and on a phone the page scrolls as usual. */
export function ReportView({ report }: { report: Report }) {
  const [search, setSearch] = useSearchParams();
  const [shown, setShown] = useState<Shown>("all"); // the severity the review is limited to
  const [target, setTarget] = useState<string | null>(null); // the section to jump to
  const chatBeside = useMedia("(min-width: 80rem)");
  const main = useRef<HTMLElement>(null);
  const body = useRef<HTMLDivElement>(null);

  const tabs: Tab[] = [
    { id: "overview", label: "Overview" },
    { id: "review", label: reviewTitle(report.source), shortLabel: "Review", count: report.review?.issues.length },
    ...(chatBeside ? [] : [{ id: "chat", label: "Chat" }]),
  ];
  const active = tabs.find(({ id }) => id === search.get("tab"))?.id ?? "overview";

  function choose(tab: string) {
    setSearch(tab === "overview" ? {} : { tab }, { replace: true });
    if (body.current) body.current.scrollTop = 0;
    if (main.current && main.current.getBoundingClientRect().top < 0) main.current.scrollIntoView({ behavior: "instant" });
  }

  function open(tab: string, id: string) {
    if (tab !== active) choose(tab);
    setShown("all");
    setTarget(id);
  }

  // The other tab can arrive a moment later, so the target stays until its section is on the page.
  useEffect(() => {
    const section = target && document.getElementById(target);
    if (!section) return;
    section.focus({ preventScroll: true });
    section.scrollIntoView();
    setTarget(null);
  }, [target, active, shown]);

  const chatting = active === "chat";
  return (
    <div className="flex min-h-dvh flex-col lg:h-dvh">
      <header className="flex flex-wrap items-center gap-x-[clamp(1rem,2.5vw,2.25rem)] gap-y-1 px-4 pt-2 pb-2.5 lg:flex-nowrap lg:px-5">
        <Logo small />
        <div className="min-w-0 max-lg:order-1 max-lg:w-full lg:flex-1">
          <h1 className="text-[1.4rem] break-words lg:line-clamp-2 lg:text-[1.5rem]" title={report.title}>
            {report.title}
          </h1>
          <PaperDetails paper={report} model={report.model} />
        </div>
        <Link to={HOME} className="btn max-lg:ml-auto max-sm:px-3">
          <Plus size={18} aria-hidden />
          <span className="max-sm:sr-only">New paper</span>
        </Link>
        <AccountMenu />
        <ThemeSwitch />
      </header>

      <div className="grid flex-1 gap-3.5 px-3 pb-3 sm:px-3.5 sm:pb-3.5 lg:min-h-0 lg:grid-cols-[15.5rem_minmax(0,1fr)] xl:grid-cols-[15.5rem_minmax(0,1fr)_22rem]">
        <Contents report={report} onOpen={open} />

        <main id="main" ref={main} tabIndex={-1} className="flex min-h-0 min-w-0 flex-col [--fill:var(--bg)] max-xl:framed xl:contents">
          <div className={`flex min-h-0 min-w-0 flex-col xl:framed ${chatting ? "" : "flex-1"}`}>
            <div className="z-10 overflow-x-auto rounded-t-[9px] border-b border-line bg-panel [scrollbar-width:none] max-lg:sticky max-lg:top-0">
              <Tabs tabs={tabs} active={active} onChange={choose} />
            </div>
            {!chatting && (
              <div
                ref={body}
                role="tabpanel"
                id={`panel-${active}`}
                aria-labelledby={`tab-${active}`}
                // Relative, so the text for screen readers inside doesn't make the whole page scroll.
                className="@container relative min-h-0 flex-1 px-5 sm:px-6 lg:overflow-y-auto"
              >
                {active === "review" ? (
                  <Review review={report.review} source={report.source} shown={shown} onShow={setShown} />
                ) : (
                  <Overview report={report} />
                )}
              </div>
            )}
          </div>
          <section
            {...(chatBeside
              ? { "aria-label": "Ask this paper" }
              : { role: "tabpanel", id: "panel-chat", "aria-labelledby": "tab-chat" })}
            className={`flex min-h-0 min-w-0 flex-1 flex-col xl:framed xl:[--fill:var(--panel-deep)] ${chatting ? "" : "max-xl:hidden"}`}
          >
            <Chat id={report.id} />
          </section>
        </main>
      </div>
    </div>
  );
}
