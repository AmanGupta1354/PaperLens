import type { FieldName, OverviewField, Report } from "../api";
import { Quote } from "./Quote";
import { Section } from "./Section";

export const FIELDS: { name: FieldName; label: string }[] = [
  { name: "problem", label: "Problem" },
  { name: "method", label: "Method" },
  { name: "dataset", label: "Dataset" },
  { name: "results", label: "Results" },
  { name: "limitations", label: "Limitations" },
];

function Field({ field }: { field: OverviewField }) {
  if (!field.found) return <p className="text-muted">The paper doesn't say.</p>;
  return (
    <>
      <p className="max-w-[68ch] leading-[1.65]">{field.summary}</p>
      {field.evidence.length === 0 ? (
        <p className="mt-3 text-sm text-muted">No quote could be confirmed for this point. Check it against the paper.</p>
      ) : (
        <ul className="mt-4 space-y-3">
          {field.evidence.map((item) => (
            <li key={`${item.page}-${item.quote}`}>
              <Quote {...item} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export function Overview({ report }: { report: Report }) {
  const { kept, dropped } = report.quotes;
  return (
    <>
      {report.model.shortened && (
        <p className="mt-6 max-w-[70ch] border-l-2 border-amber pl-4 text-[15px] leading-relaxed">
          This paper is too long for {report.model.provider}'s limits, so the overview is based on parts of each section.
          Details may be missing.
        </p>
      )}
      {FIELDS.map(({ name, label }) => (
        <Section key={name} id={`overview-${name}`} title={label}>
          <Field field={report.overview[name]} />
        </Section>
      ))}
      <p className="max-w-[72ch] border-t border-line py-6 text-sm leading-relaxed text-muted">
        {kept === 1 ? "1 quote was" : `${kept} quotes were`} found on the page cited.
        {dropped > 0 && ` ${dropped} didn't match and ${dropped === 1 ? "was" : "were"} removed.`} Summaries are written by an
        AI model and can be wrong.
      </p>
    </>
  );
}
