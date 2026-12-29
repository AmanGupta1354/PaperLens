import { Check, CircleAlert, LoaderCircle } from "lucide-react";

import type { Status, StepStatus } from "../api";

const SPOKEN: Record<StepStatus, string> = {
  pending: "Waiting",
  running: "In progress",
  done: "Done",
  failed: "Failed",
};

function StepIcon({ status }: { status: StepStatus }) {
  if (status === "done") return <Check size={18} strokeWidth={2.5} className="text-mint" aria-hidden />;
  if (status === "running") return <LoaderCircle size={18} className="animate-spin text-accent" aria-hidden />;
  if (status === "failed") return <CircleAlert size={18} className="text-coral" aria-hidden />;
  return <span className="block size-1.5 rounded-full bg-edge" aria-hidden />;
}

export function Progress({ status }: { status: Status }) {
  return (
    <ol aria-live="polite" className="framed divide-y divide-line px-5 py-1.5">
      {status.steps.map((step) => (
        <li key={step.key} className="grid grid-cols-[1.9rem_minmax(0,1fr)] py-2.5">
          <span className="flex h-6 w-[18px] items-center justify-center">
            <StepIcon status={step.status} />
          </span>
          <span className={step.status === "pending" ? "text-muted" : "font-semibold"}>
            {step.label}
            <span className="sr-only">: {SPOKEN[step.status]}</span>
          </span>
          {step.detail && <span className="col-start-2 text-sm break-words text-muted">{step.detail}</span>}
        </li>
      ))}
    </ol>
  );
}
