import type { FieldName, OverviewField, Report } from "../api";
import { Quote } from "./Quote";

const FIELDS: { name: FieldName; label: string }[] = [
  { name: "problem", label: "Problem" },
  { name: "method", label: "Method" },
  { name: "dataset", label: "Dataset" },
  { name: "results", label: "Results" },
  { name: "limitations", label: "Limitations" },
];

function Field({ label, field }: { label: string; field: OverviewField }) {
  return (
    <section className="grid gap-x-10 gap-y-3 border-b border-rule py-9 md:grid-cols-[9rem_1fr]">
      <h2 className="text-xl font-semibold tracking-tight text-ink">{label}</h2>
      {!field.found ? (
        <p className="text-[17px] leading-relaxed text-muted">The paper doesn't say.</p>
      ) : (
        <div className="min-w-0">
          <p className="max-w-[68ch] text-[17px] leading-[1.65]">{field.summary}</p>
          {field.evidence.length === 0 ? (
            <p className="mt-4 text-[15px] text-muted">
              No quote could be confirmed for this point. Check it against the paper.
            </p>
          ) : (
            <ul className="mt-5 space-y-3.5">
              {field.evidence.map((item) => (
                <li key={`${item.page}-${item.quote}`}>
                  <Quote {...item} />
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

export function Overview({ report }: { report: Report }) {
  const { kept, dropped } = report.quotes;
  return (
    <>
      <div>
        {FIELDS.map(({ name, label }) => (
          <Field key={name} label={label} field={report.overview[name]} />
        ))}
      </div>
      <p className="pt-6 text-[15px] leading-relaxed text-muted">
        {kept === 1 ? "1 quote was" : `${kept} quotes were`} found on the page cited.
        {dropped > 0 && ` ${dropped} didn't match and ${dropped === 1 ? "was" : "were"} removed.`} Summaries are
        written by an AI model and can be wrong.
      </p>
    </>
  );
}
