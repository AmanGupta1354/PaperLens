import { TriangleAlert } from "lucide-react";
import { Link } from "react-router-dom";

import type { CheckKey, Issue, Report, Review as ReviewData, Severity, Strength } from "../api";
import { Quote } from "./Quote";
import { Section } from "./Section";

export type Shown = Severity | "all";

export const reviewTitle = (source: Report["source"]) =>
  source === "arxiv" ? "Strengths and Weaknesses" : "Mistakes and Improvements";

export const SEVERITIES: { key: Severity; label: string; meaning: string; colour: string }[] = [
  { key: "high", label: "High", meaning: "Could change the conclusions or mislead readers", colour: "var(--coral)" },
  { key: "medium", label: "Medium", meaning: "Weakens the paper", colour: "var(--amber)" },
  { key: "low", label: "Low", meaning: "A small improvement", colour: "var(--muted)" },
];

const CHECKS: Record<CheckKey, string> = {
  sections: "Missing sections",
  references: "References",
  numbers: "Text and tables",
  clarity: "Writing clarity",
  claims: "Unsupported claims",
  methodology: "Methodology",
  strengths: "Strengths",
};

const issues = (count: number) => (count === 1 ? "1 issue" : `${count} issues`);
const weaknesses = (count: number) => (count === 1 ? "1 weakness" : `${count} weaknesses`);
const strengthCount = (count: number) => (count === 1 ? "1 strength" : `${count} strengths`);

function Strengths({ strengths }: { strengths: Strength[] }) {
  return (
    <Section id="review-strengths" title="Strengths" note="What the paper does well" mark="var(--mint)">
      {strengths.length ? (
        <ul className="divide-y divide-line">
          {strengths.map((strength) => (
            <li key={strength.quote} className="space-y-3 py-6 first:pt-0 last:pb-0">
              <h3 className="text-lg leading-snug font-semibold">{strength.title}</h3>
              <p className="max-w-[68ch] leading-[1.65]">{strength.why}</p>
              <Quote page={strength.page} quote={strength.quote} />
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted">No strengths could be backed up with a line from the paper.</p>
      )}
    </Section>
  );
}

function IssueView({ issue }: { issue: Issue }) {
  return (
    <li className="py-6 first:pt-0 last:pb-0">
      <h3 className="text-lg leading-snug font-semibold">{issue.type}</h3>
      <p className="mt-0.5 text-sm text-muted">{CHECKS[issue.check]}</p>
      <p className="mt-3 mb-3.5 max-w-[68ch] leading-[1.65]">{issue.problem}</p>
      {issue.quote !== null && issue.page !== null ? (
        <Quote page={issue.page} quote={issue.quote} />
      ) : (
        <p className="inline-block rounded border border-dashed border-edge px-2.5 py-0.5 text-sm text-muted">Absent from paper</p>
      )}
      <p className="mt-4 max-w-[70ch] border-l-2 border-mint bg-deep px-4 py-2.5 leading-[1.6]">
        <span className="font-semibold text-mint">Suggested fix: </span>
        {issue.fix}
      </p>
    </li>
  );
}

function Filter({ review, value, onChange }: { review: ReviewData; value: Shown; onChange: (value: Shown) => void }) {
  const options = [
    { key: "all" as const, label: "All", count: review.issues.length },
    ...SEVERITIES.map(({ key, label }) => ({
      key,
      label,
      count: review.issues.filter((issue) => issue.severity === key).length,
    })),
  ];
  return (
    <div role="group" aria-label="Show issues by severity" className="flex flex-wrap gap-2">
      {options.map(({ key, label, count }) => (
        <button
          key={key}
          type="button"
          aria-pressed={value === key}
          disabled={count === 0}
          onClick={() => onChange(key)}
          className={`h-10 rounded-md border px-3 text-sm font-semibold transition-colors ${
            value === key
              ? "gilded"
              : "border-line hover:border-accent disabled:text-muted disabled:hover:border-line"
          }`}
        >
          {label} <span className="font-normal tabular-nums">{count}</span>
        </button>
      ))}
    </div>
  );
}

function WhatWasChecked({ review }: { review: ReviewData }) {
  const removed = review.removed.quotes + review.removed.second_look;
  return (
    <Section id="review-checked" title="What was checked">
      <table className="w-full text-left text-sm">
        <thead className="sr-only">
          <tr>
            <th>Check</th>
            <th>What was done</th>
            <th>Result</th>
          </tr>
        </thead>
        <tbody>
          {review.checks.map((check) => (
            <tr key={check.key} className="border-b border-line align-top first:border-t max-sm:flex max-sm:flex-wrap max-sm:justify-between">
              <th scope="row" className="py-3 pr-5 font-semibold whitespace-nowrap">
                {CHECKS[check.key]}
              </th>
              <td className="py-3 pr-5 text-muted max-sm:order-last max-sm:w-full max-sm:pt-0">
                {check.status === "failed" ? `This check couldn't run. ${check.note}` : check.note}
              </td>
              <td className={`py-3 text-right whitespace-nowrap ${check.status === "failed" ? "font-semibold text-coral" : ""}`}>
                {check.status === "failed"
                  ? "Not checked"
                  : !check.found
                    ? "Nothing found"
                    : check.key === "strengths"
                      ? strengthCount(check.found)
                      : issues(check.found)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-5 max-w-[72ch] text-sm leading-relaxed text-muted">
        {removed > 0 &&
          `${removed} more ${removed === 1 ? "finding was" : "findings were"} left out because the quote wasn't in the paper, or the finding was weak or repeated. `}
        {review.providers.length > 0 && `Judged by ${review.providers.join(" and ")}. `}
        An AI review can miss mistakes and raise false ones, so check each point yourself.
      </p>
    </Section>
  );
}

function Warning({ children }: { children: string }) {
  return (
    <p className="my-6 flex max-w-[72ch] gap-3 text-[15px] leading-relaxed">
      <TriangleAlert size={18} className="mt-1 shrink-0 text-amber" aria-hidden />
      {children}
    </p>
  );
}

interface Props {
  review?: ReviewData;
  source: Report["source"];
  shown: Shown;
  onShow: (shown: Shown) => void;
}

export function Review({ review, source, shown, onShow }: Props) {
  if (!review)
    return (
      <div className="py-8">
        <h2 className="text-2xl">This report has no review</h2>
        <p className="mt-2 max-w-[62ch] leading-relaxed text-muted">
          It was made before PaperLens could review papers.{" "}
          <Link to="/" className="link underline">
            Upload the paper again
          </Link>{" "}
          to get one.
        </p>
      </div>
    );

  const total = review.issues.length;
  const failed = review.checks.filter((check) => check.status === "failed").length;
  const arxiv = source === "arxiv";
  const strengthsChecked = review.checks.some((check) => check.key === "strengths" && check.status === "done");

  return (
    <>
      {failed > 0 && (
        <Warning>
          {`${failed} of ${review.checks.length} checks couldn't run, so this review is incomplete. ${arxiv ? "Search for the paper and send it to the agent" : "Upload the paper"} again later for a full one.`}
        </Warning>
      )}
      {review.second_look === "failed" && total > 0 && (
        <Warning>These issues didn't get a second look, so more of them than usual may be wrong.</Warning>
      )}
      {review.shortened && (
        <Warning>This paper is too long for the AI model's limits, so parts of it weren't reviewed.</Warning>
      )}

      {arxiv && strengthsChecked && <Strengths strengths={review.strengths ?? []} />}

      {total === 0 ? (
        <div className="border-t border-line py-7 first:border-t-0">
          <h2 className="text-2xl">{arxiv ? "No weaknesses found" : "No issues found"}</h2>
          <p className="mt-2 max-w-[62ch] leading-relaxed text-muted">
            {failed > 0
              ? "The checks that ran found nothing to fix."
              : "Every check ran and found nothing to fix. That doesn't prove the paper is free of mistakes."}
          </p>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-3 border-t border-line py-5 first:border-t-0">
            <p>
              <span className="font-semibold">{(arxiv ? weaknesses : issues)(total)} to look at</span>, the most serious first.
            </p>
            <Filter review={review} value={shown} onChange={onShow} />
          </div>
          {SEVERITIES.filter(({ key }) => shown === "all" || shown === key).map(({ key, label, meaning, colour }) => {
            const group = review.issues.filter((issue) => issue.severity === key);
            if (!group.length) return null;
            return (
              <Section key={key} id={`review-${key}`} title={label} note={meaning} mark={colour}>
                <ul className="divide-y divide-line">
                  {group.map((issue) => (
                    <IssueView key={`${issue.check}-${issue.type}-${issue.quote}`} issue={issue} />
                  ))}
                </ul>
              </Section>
            );
          })}
        </>
      )}
      <WhatWasChecked review={review} />
    </>
  );
}
