import { Check, CircleAlert, LoaderCircle } from "lucide-react";

import type { Status, StepStatus } from "../api";

const SPOKEN: Record<StepStatus, string> = {
  pending: "Waiting",
  running: "In progress",
  done: "Done",
  failed: "Failed",
};

function StepIcon({ status }: { status: StepStatus }) {
  if (status === "done") return <Check size={20} strokeWidth={2.5} className="text-teal" aria-hidden />;
  if (status === "running") return <LoaderCircle size={20} className="animate-spin text-ink" aria-hidden />;
  if (status === "failed") return <CircleAlert size={20} className="text-alert" aria-hidden />;
  return <span className="block size-2 rounded-full bg-rule" aria-hidden />;
}

export function Progress({ status }: { status: Status }) {
  return (
    <ol className="mt-10 max-w-2xl" aria-live="polite">
      {status.steps.map((step) => (
        <li key={step.key} className="flex items-start gap-4 border-t border-rule py-4 last:border-b">
          <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center">
            <StepIcon status={step.status} />
          </span>
          <span className="flex min-w-0 flex-1 flex-wrap items-baseline justify-between gap-x-6 gap-y-0.5">
            <span className={step.status === "pending" ? "text-muted" : "font-medium"}>
              {step.label}
              <span className="sr-only">: {SPOKEN[step.status]}</span>
            </span>
            {step.detail && <span className="text-[15px] text-muted">{step.detail}</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}
