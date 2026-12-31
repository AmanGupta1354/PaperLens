import { BookOpenText, Library, MessageSquareText, SearchCheck } from "lucide-react";
import { useEffect } from "react";
import { Link } from "react-router-dom";

import { HOME, useAuth } from "../auth";
import { Header, navLink } from "../components/Header";
import { Layers } from "../components/Layers";
import { SourceNote } from "../components/SourceNote";
import { useConfig } from "../useConfig";

const OFFERS = [
  { Icon: BookOpenText, name: "Overview", text: "Problem, method, dataset, results and limitations, each with the lines behind it." },
  { Icon: SearchCheck, name: "Review", text: "Six checks look for mistakes, and every issue comes with a suggested fix." },
  { Icon: MessageSquareText, name: "Chat", text: "Answers that name their pages. If the paper doesn't say, you're told so." },
  { Icon: Library, name: "arXiv search", text: "Find a paper by topic, title or author, then send it to the agent." },
];

const STAGES = [
  {
    name: "It reads the pages",
    text: "A paper from arXiv is downloaded first. PaperLens pulls out the text and finds the sections. A scan with no readable text is turned away with a clear message.",
  },
  {
    name: "It answers five questions",
    text: "What problem does the paper tackle? What did the authors do, and with what data? What did they find, and what do they admit is weak?",
  },
  {
    name: "It looks for mistakes",
    text: "The checks cover missing sections, references, numbers that don't match the tables, unclear writing, unsupported claims and methodology. For arXiv papers, you also see what the paper does well.",
  },
  {
    name: "It checks its own quotes",
    text: "Every quote is looked up on the page it cites. If the words aren't there, the quote is removed before you see it.",
  },
  {
    name: "You ask the rest",
    text: "Ask anything about the paper in the chat. If the paper doesn't cover your question, you're told so instead of getting a guess.",
  },
];

const PRIVACY = [
  {
    name: "Your files",
    text: "The PDF is deleted as soon as its analysis ends. The extracted text, the report and your questions are kept in your account until you delete them. Other people here can't open them.",
  },
  {
    name: "arXiv papers",
    text: "These papers are public, so their reports are shared: anyone here who opens the same version gets the same report. Your questions about it stay private. Your search words are sent to arXiv.",
  },
  {
    name: "Your account",
    text: "PaperLens keeps your email address, and your password only as a code that can't be turned back. You can delete your account at any time, with everything that belongs only to you.",
  },
];

function Start() {
  const { user } = useAuth();
  const { config } = useConfig();
  const main = "btn btn-primary h-12.5 px-6 text-[1.05rem]";
  if (user)
    return (
      <Link to={HOME} className={main}>
        Open your papers
      </Link>
    );
  if (config?.sign_ups === false)
    return (
      <Link to="/sign-in" className={main}>
        Sign in
      </Link>
    );
  return (
    <>
      <Link to="/sign-up" className={main}>
        Create an account
      </Link>
      <Link to="/sign-in" className="btn h-12.5 px-6 text-[1.05rem]">
        Sign in
      </Link>
    </>
  );
}

export function Home() {
  const { user } = useAuth();
  useEffect(() => {
    document.title = "PaperLens";
  }, []);

  return (
    <>
      <Header>
        <a href="#how" className={navLink}>
          How it works
        </a>
        <a href="#privacy" className={navLink}>
          Privacy
        </a>
        {!user && (
          <Link to="/sign-in" className={navLink}>
            Sign in
          </Link>
        )}
      </Header>

      <main id="main">
        <section className="grid grid-cols-1 items-center overflow-x-clip gap-x-[clamp(1rem,4vw,4rem)] gap-y-8 px-[var(--side)] pt-6 pb-8 lg:min-h-[calc(100dvh-14.5rem)] lg:grid-cols-[minmax(0,1fr)_minmax(0,1.02fr)] lg:pt-0">
          <div>
            <h1 className="max-w-[11ch] text-[clamp(2.9rem,5.6vw,5.4rem)] leading-[1.02] tracking-[-0.015em]">
              Know which page says it.
            </h1>
            <p className="mt-5 mb-8 max-w-[36rem] text-lg">
              Paste an arXiv link or upload a PDF. PaperLens sums the paper up, looks for its mistakes and answers your
              questions, with the lines from the paper behind every point.
            </p>
            <div className="flex flex-wrap gap-3">
              <Start />
            </div>
          </div>
          <Layers />
        </section>

        <ul className="mx-[var(--side)] grid border-t border-line sm:grid-cols-2 lg:grid-cols-4">
          {OFFERS.map(({ Icon, name, text }) => (
            <li
              key={name}
              className="flex gap-3 border-line py-5 max-sm:border-b sm:border-l sm:px-5 sm:pb-7 sm:max-lg:odd:border-l-0 sm:max-lg:odd:pl-0 lg:first:border-l-0 lg:first:pl-0"
            >
              <Icon size={20} className="mt-0.5 shrink-0 text-accent" aria-hidden />
              <div>
                <h2 className="font-sans text-base leading-[1.4] font-semibold">{name}</h2>
                <p className="text-sm text-muted">{text}</p>
              </div>
            </li>
          ))}
        </ul>

        <section
          id="how"
          className="grid gap-x-[clamp(2rem,6vw,6rem)] gap-y-8 bg-deep px-[var(--side)] pt-[clamp(4rem,9vw,7rem)] pb-16 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.7fr)]"
        >
          <div>
            <h2 className="text-[clamp(2.1rem,3.6vw,3.2rem)]">How it works</h2>
            <p className="mt-4 max-w-[26rem] text-muted">
              An AI model writes the report, so it can miss mistakes and raise false ones. That's why each point shows its
              page: you can check it yourself.
            </p>
          </div>
          <ol>
            {STAGES.map((stage, index) => (
              <li key={stage.name} className="grid grid-cols-[3.2rem_minmax(0,1fr)] border-t border-line py-5">
                <span aria-hidden className="font-heading text-[1.9rem] leading-none text-accent">
                  {index + 1}
                </span>
                <div>
                  <h3 className="text-lg leading-[1.4] font-semibold">{stage.name}</h3>
                  <p className="max-w-[62ch] text-muted">{stage.text}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      </main>

      <footer id="privacy" className="bg-deep px-[var(--side)] pb-12">
        <div className="grid gap-x-[clamp(2rem,4vw,4rem)] gap-y-8 border-t border-line pt-10 md:grid-cols-3">
          {PRIVACY.map(({ name, text }) => (
            <div key={name}>
              <h2 className="text-2xl">{name}</h2>
              <p className="mt-2.5 max-w-[62ch] text-[15px] leading-relaxed text-muted">{text}</p>
            </div>
          ))}
        </div>
        <SourceNote className="mt-10 border-t border-line pt-6" />
      </footer>
    </>
  );
}
