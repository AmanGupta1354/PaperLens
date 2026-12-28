import { useEffect, useState } from "react";

import { getConfig, type Config } from "../api";
import { Header } from "../components/Header";
import { Specimen } from "../components/Specimen";
import { UploadZone } from "../components/UploadZone";

const STAGES = [
  {
    name: "Reads the pages",
    text: "It pulls out the text and finds the sections. A scan with no readable text is turned away with a clear message.",
  },
  {
    name: "Answers five questions",
    text: "What problem does the paper tackle? What did the authors do, and with what data? What did they find, and what do they admit is weak?",
  },
  {
    name: "Looks for mistakes",
    text: "Six checks cover missing sections, references, numbers that don't match the tables, unclear writing, unsupported claims and methodology. Each issue comes with a suggested fix.",
  },
  {
    name: "Checks its own quotes",
    text: "Every quote is looked up on the page it cites. If the words aren't there, the quote is removed before you see it.",
  },
  {
    name: "Takes your questions",
    text: "Ask anything about the paper in the Chat tab. Each answer names its pages. If the paper doesn't cover your question, you're told so instead of getting a guess.",
  },
];

export function Home() {
  const [config, setConfig] = useState<Config | null>(null);
  const [configError, setConfigError] = useState<string | null>(null);

  useEffect(() => {
    document.title = "PaperLens";
    const controller = new AbortController();
    getConfig(controller.signal)
      .then(setConfig)
      .catch((error) => {
        if (!controller.signal.aborted) setConfigError(error.message);
      });
    return () => controller.abort();
  }, []);

  return (
    <div className="flex min-h-screen flex-col">
      <Header>
        <a href="#how" className="rounded px-2 py-2 text-muted transition-colors hover:text-ink">
          How it works
        </a>
        <a href="#privacy" className="rounded px-2 py-2 text-muted transition-colors hover:text-ink">
          Your files
        </a>
      </Header>

      <main className="flex-1">
        <section className="bg-desk">
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-12 sm:px-8 lg:grid-cols-[1.05fr_1fr] lg:gap-16 lg:py-20">
            <div>
              <h1 className="max-w-[15ch] text-[2.6rem] leading-[1.06] font-semibold tracking-[-0.025em] text-ink sm:text-[3.4rem]">
                Know what a paper says, and which page says it
              </h1>
              <p className="mt-5 mb-8 max-w-[52ch] text-lg leading-relaxed text-body">
                Upload a research paper. PaperLens sums up its problem, method, dataset, results and limitations, and
                shows the lines each point came from. It also reviews the paper for mistakes and answers your questions.
              </p>
              <UploadZone config={config} configError={configError} />
            </div>
            <Specimen />
          </div>
        </section>

        <section id="how" className="mx-auto max-w-6xl scroll-mt-6 px-5 py-16 sm:px-8 lg:py-24">
          <div className="grid gap-10 lg:grid-cols-[1fr_1.6fr] lg:gap-16">
            <h2 className="max-w-[14ch] text-3xl leading-tight font-semibold tracking-tight text-ink">
              What happens to your paper
            </h2>
            <ol>
              {STAGES.map((stage) => (
                <li
                  key={stage.name}
                  className="grid gap-x-8 gap-y-1.5 border-t border-rule py-6 first:border-t-0 first:pt-0 sm:grid-cols-[13rem_1fr]"
                >
                  <h3 className="text-lg font-semibold text-ink">{stage.name}</h3>
                  <p className="max-w-[60ch] leading-relaxed text-muted">{stage.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>
      </main>

      <footer id="privacy" className="scroll-mt-6 bg-ink text-white">
        <div className="mx-auto grid max-w-6xl gap-x-16 gap-y-4 px-5 py-12 sm:px-8 lg:grid-cols-[1fr_1.6fr]">
          <h2 className="text-xl font-semibold">Your files</h2>
          <p className="max-w-[65ch] leading-relaxed text-white/85">
            The PDF is deleted as soon as its analysis ends. The extracted text, the report and your chat are kept so you can come
            back to them, and only this browser can open them. If you clear your cookies, you lose access.
          </p>
        </div>
      </footer>
    </div>
  );
}
