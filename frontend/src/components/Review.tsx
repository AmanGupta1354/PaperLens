import { CircleAlert } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import type { CheckKey, Issue, Report, Review as ReviewData, Severity, Strength } from "../api";
import { Quote } from "./Quote";

export const reviewTitle = (source: Report["source"]) =>
  source === "arxiv" ? "Strengths and Weaknesses" : "Mistakes and Improvements";

const SEVERITIES: { key: Severity; label: string; meaning: string }[] = [
  { key: "high", label: "High", meaning: "Could change the conclusions or mislead readers" },
  { key: "medium", label: "Medium", meaning: "Weakens the paper" },
  { key: "low", label: "Low", meaning: "A small improvement" },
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
    <section className="grid gap-x-10 gap-y-5 border-b border-rule py-9 md:grid-cols-[9rem_1fr]">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-teal">Strengths</h2>
        <p className="mt-1 text-[15px] leading-snug text-muted">What the paper does well</p>
      </div>
      {strengths.length ? (
        <ul className="min-w-0 divide-y divide-rule">
          {strengths.map((strength) => (
            <li key={strength.quote} className="py-8 first:pt-0 last:pb-0">
              <h3 className="text-[19px] leading-snug font-semibold text-ink">{strength.title}</h3>
              <p className="mt-2 max-w-[68ch] text-[17px] leading-[1.65]">{strength.why}</p>
              <div className="mt-4">
                <Quote page={strength.page} quote={strength.quote} />
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-[17px] text-muted">No strengths could be backed up with a line from the paper.</p>
      )}
    </section>
  );
}

function IssueView({ issue }: { issue: Issue }) {
  return (
    <li className="py-8 first:pt-0 last:pb-0">
      <h3 className="text-[19px] leading-snug font-semibold text-ink">{issue.type}</h3>
      <p className="mt-0.5 text-[15px] text-muted">{CHECKS[issue.check]}</p>
      <p className="mt-3 max-w-[68ch] text-[17px] leading-[1.65]">{issue.problem}</p>
      <div className="mt-4">
        {issue.quote !== null && issue.page !== null ? (
          <Quote page={issue.page} quote={issue.quote} />
        ) : (
          <p className="inline-block border-b-2 border-dashed border-rule-strong pb-0.5 text-[15px] font-medium text-muted">
            Absent from paper
          </p>
        )}
      </div>
      <p className="mt-4 max-w-[68ch] text-[17px] leading-[1.65]">
        <span className="font-semibold text-teal">Suggested fix: </span>
        {issue.fix}
      </p>
    </li>
  );
}

function Filter({ review, value, onChange }: { review: ReviewData; value: Severity | "all"; onChange: (value: Severity | "all") => void }) {
  const options = [
    { key: "all" as const, label: "All", count: review.issues.length },
    ...SEVERITIES.map(({ key, label }) => ({
      key,
      label,
      count: review.issues.filter((issue) => issue.severity === key).length,
    })),
  ];
  return (
    <div role="group" aria-label="Show issues by severity" className="flex flex-wrap gap-x-1 gap-y-2">
      {options.map(({ key, label, count }) => (
        <button
          key={key}
          type="button"
          aria-pressed={value === key}
          disabled={count === 0}
          onClick={() => onChange(key)}
          className={`h-11 rounded-md px-3.5 text-[15px] font-semibold transition-colors ${
            value === key ? "bg-ink text-white" : "text-ink hover:bg-desk disabled:text-muted disabled:hover:bg-transparent"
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
    <section className="grid gap-x-10 gap-y-3 py-9 md:grid-cols-[9rem_1fr]">
      <h2 className="text-xl font-semibold tracking-tight text-ink">What was checked</h2>
      <div className="min-w-0">
        <table className="w-full text-left text-[15px]">
          <thead className="sr-only">
            <tr>
              <th>Check</th>
              <th>What was done</th>
              <th>Result</th>
            </tr>
          </thead>
          <tbody>
            {review.checks.map((check) => (
              <tr key={check.key} className="border-b border-rule align-top first:border-t max-sm:flex max-sm:flex-wrap max-sm:justify-between">
                <th scope="row" className="py-3 pr-5 font-semibold whitespace-nowrap">
                  {CHECKS[check.key]}
                </th>
                <td className="py-3 pr-5 text-muted max-sm:order-last max-sm:w-full max-sm:pt-0">
                  {check.status === "failed" ? `This check couldn't run. ${check.note}` : check.note}
                </td>
                <td className={`py-3 text-right whitespace-nowrap ${check.status === "failed" ? "font-semibold text-alert" : ""}`}>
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
        <p className="mt-5 max-w-[72ch] text-[15px] leading-relaxed text-muted">
          {removed > 0 &&
            `${removed} more ${removed === 1 ? "finding was" : "findings were"} left out because the quote wasn't in the paper, or the finding was weak or repeated. `}
          {review.providers.length > 0 && `Judged by ${review.providers.join(" and ")}. `}
          An AI review can miss mistakes and raise false ones, so check each point yourself.
        </p>
      </div>
    </section>
  );
}

function Warning({ children }: { children: string }) {
  return (
    <p className="mt-8 flex max-w-[72ch] gap-3 text-[15px] leading-relaxed">
      <CircleAlert size={20} className="mt-0.5 shrink-0 text-alert" aria-hidden />
      {children}
    </p>
  );
}

export function Review({ review, source }: { review?: ReviewData; source: Report["source"] }) {
  const [shown, setShown] = useState<Severity | "all">("all");

  if (!review)
    return (
      <div className="pt-10">
        <h2 className="text-2xl font-semibold tracking-tight text-ink">This report has no review</h2>
        <p className="mt-2 max-w-[62ch] text-[17px] leading-relaxed text-muted">
          It was made before PaperLens could review papers.{" "}
          <Link to="/" className="font-semibold text-teal underline underline-offset-4">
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
        <div className="border-b border-rule py-10">
          <h2 className="text-2xl font-semibold tracking-tight text-ink">{arxiv ? "No weaknesses found" : "No issues found"}</h2>
          <p className="mt-2 max-w-[62ch] text-[17px] leading-relaxed text-muted">
            {failed > 0
              ? "The checks that ran found nothing to fix."
              : "Every check ran and found nothing to fix. That doesn't prove the paper is free of mistakes."}
          </p>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-4 border-b border-rule py-7">
            <p className="text-[17px]">
              <span className="font-semibold">{(arxiv ? weaknesses : issues)(total)} to look at</span>, the most serious first.
            </p>
            <Filter review={review} value={shown} onChange={setShown} />
          </div>
          {SEVERITIES.filter(({ key }) => shown === "all" || shown === key).map(({ key, label, meaning }) => {
            const group = review.issues.filter((issue) => issue.severity === key);
            if (!group.length) return null;
            return (
              <section key={key} className="grid gap-x-10 gap-y-5 border-b border-rule py-9 md:grid-cols-[9rem_1fr]">
                <div>
                  <h2 className={`text-xl font-semibold tracking-tight ${key === "high" ? "text-alert" : "text-ink"}`}>
                    {label}
                  </h2>
                  <p className="mt-1 text-[15px] leading-snug text-muted">{meaning}</p>
                </div>
                <ul className="min-w-0 divide-y divide-rule">
                  {group.map((issue) => (
                    <IssueView key={`${issue.check}-${issue.type}-${issue.quote}`} issue={issue} />
                  ))}
                </ul>
              </section>
            );
          })}
        </>
      )}
      <WhatWasChecked review={review} />
    </>
  );
}
