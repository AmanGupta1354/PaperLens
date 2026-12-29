import type { CSSProperties, ReactNode } from "react";

// An invented paper about street flooding, so the example doesn't quote or accuse anyone.
// The traced line goes through the second row from the front, so the traced section stands there.
const SECTIONS: [string, number][] = [
  ["Abstract", 1],
  ["Introduction", 1],
  ["Related work", 2],
  ["Sensors and storms", 3],
  ["The network", 4],
  ["Training", 4],
  ["Table 2", 5],
  ["Results", 5],
  ["References", 7],
];
const TRACED = "Results";

/** Places are in percent. The first one is where the line goes through. */
const QUOTES: { text: string; from: string; at: [number, number]; traced?: boolean }[] = [
  { text: "“an error of 6.8 cm”", from: "Results, p. 5", at: [6, 74.5], traced: true },
  { text: "7.9 cm", from: "Table 2, p. 5", at: [54, 74.5], traced: true },
  { text: "“1,240 storm events”", from: "Data, p. 3", at: [6, 51] },
  { text: "“a graph network”", from: "Method, p. 4", at: [54, 51] },
  { text: "“fewer than ten gauges”", from: "Problem, p. 1", at: [6, 27.5] },
  { text: "“in any coastal city”", from: "Claims, p. 6", at: [54, 27.5] },
  { text: "“the first hour”", from: "Results, p. 5", at: [6, 5] },
];

const ISSUES: { title: string; page: number; colour: string; top: number }[] = [
  { title: "“Any coastal city” goes further than the three cities tested", page: 6, colour: "var(--coral)", top: 8 },
  { title: "The number of test storms is missing", page: 3, colour: "var(--amber)", top: 33 },
  { title: "Reference 14 is never cited", page: 7, colour: "var(--muted)", top: 55 },
];
const FOUND = "The text says 6.8 cm, but Table 2 says 7.9 cm";

function Layer({ name, title, level, children }: { name: string; title: string; level: number; children: ReactNode }) {
  return (
    <figure className={`layer layer-${name}`} style={{ "--level": level } as CSSProperties}>
      <div>{children}</div>
      <figcaption>{title}</figcaption>
    </figure>
  );
}

/** What PaperLens does, as a picture: one mistake traced from the paper, over its quotes, to the review. */
export function Layers() {
  return (
    <div
      className="layers"
      role="img"
      aria-label={`Three layers made from an invented paper: its sections, the quotes found on their pages, and the review. A line traces one issue through all three: ${FOUND}, page 5.`}
    >
      <div className="layers-stage" aria-hidden>
        <Layer name="paper" title="The paper" level={0}>
          <ul>
            {SECTIONS.map(([section, page]) => (
              <li key={section} className={section === TRACED ? "traced" : undefined}>
                {section}
                <span>{page}</span>
              </li>
            ))}
          </ul>
        </Layer>
        <Layer name="quotes" title="Quotes, with their pages" level={1}>
          <svg viewBox="0 0 100 100" preserveAspectRatio="none">
            <line x1="47" y1="82" x2="54" y2="82" />
          </svg>
          <ul>
            {QUOTES.map(({ text, from, at: [left, top], traced }) => (
              <li key={text} className={traced ? "traced" : undefined} style={{ left: `${left}%`, top: `${top}%` }}>
                {text}
                <span>{from}</span>
              </li>
            ))}
          </ul>
        </Layer>
        <Layer name="review" title="The review" level={2}>
          <ul>
            {ISSUES.map(({ title, page, colour, top }) => (
              <li key={title} style={{ top: `${top}%`, "--severity": colour } as CSSProperties}>
                {title}
                <span>Page {page}</span>
              </li>
            ))}
            <li className="traced" style={{ top: "76%" }}>
              {FOUND}
              <span>Page 5</span>
            </li>
          </ul>
        </Layer>
        <div className="trace" style={{ "--level": 0 } as CSSProperties} />
        <div className="trace" style={{ "--level": 1 } as CSSProperties} />
        <div className="beam" />
      </div>
    </div>
  );
}
