import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";

/** Something went wrong. Place it in a live region, or set `alert` when it appears with the page. */
export function Problem({ children, alert = false, className = "" }: { children: ReactNode; alert?: boolean; className?: string }) {
  return (
    <p role={alert ? "alert" : undefined} className={`flex max-w-[68ch] gap-2.5 leading-relaxed text-coral ${className}`}>
      <CircleAlert size={20} className="mt-[3px] shrink-0" aria-hidden />
      <span className="min-w-0">{children}</span>
    </p>
  );
}
