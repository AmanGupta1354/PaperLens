import type { CSSProperties } from "react";

// An invented paper, so the example doesn't quote anyone's work.
const LINES = [
  {
    before: "City drainage models need dense rainfall data, yet most cities run fewer than ten gauges. ",
    marked: "Forecasts therefore miss the short, local storms that cause most street flooding.",
    after: "",
    note: "Problem",
  },
  {
    before: "We train a graph network on street elevation and ",
    marked: "1,240 storm events recorded in three cities between 2014 and 2022.",
    after: " Each event includes depth readings from roadside sensors.",
    note: "Dataset",
  },
  {
    before: "Against the drainage model now in use, ",
    marked: "our network cuts mean depth error from 11.2 cm to 6.8 cm.",
    after: " The gain is largest in the first hour of a storm.",
    note: "Results",
  },
  {
    before: "",
    marked: "We did not test cities below sea level,",
    after: " where tides as well as rain drive flooding.",
    note: "Limitations",
  },
];

/** A marked-up page: what PaperLens does, shown on a sample. */
export function Specimen() {
  return (
    <figure>
      <div className="border border-rule bg-white px-6 pt-8 pb-5 shadow-[6px_6px_0_var(--color-rule)] sm:pr-4 sm:pl-9">
        <p className="mb-6 max-w-[26ch] font-paper text-[22px] leading-tight font-semibold">
          Forecasting street flooding from a handful of rain gauges
        </p>
        <div className="space-y-4">
          {LINES.map((line, index) => (
            <div
              key={line.note}
              className="grid gap-x-5 gap-y-1 sm:grid-cols-[1fr_5.75rem]"
              style={{ "--turn": index } as CSSProperties}
            >
              <p className="font-paper text-[15.5px] leading-[1.65]">
                {line.before}
                <mark className="marker stroke-in">{line.marked}</mark>
                {line.after}
              </p>
              <p className="note-in order-first border-teal text-sm font-semibold text-teal sm:order-none sm:mt-1 sm:self-start sm:border-l-2 sm:pl-3">
                {line.note}
              </p>
            </div>
          ))}
        </div>
        <p className="mt-7 text-center font-paper text-sm text-muted">4</p>
      </div>
      <figcaption className="mt-5 text-sm text-balance text-muted">
        A sample page. PaperLens finds these lines and tells you which page they're on.
      </figcaption>
    </figure>
  );
}
