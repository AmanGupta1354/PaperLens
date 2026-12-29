import { Eye, EyeOff, LoaderCircle } from "lucide-react";
import { useId, useState, type InputHTMLAttributes, type ReactNode } from "react";

import { Problem } from "./Problem";

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: ReactNode;
  hint?: string;
  /** Stands on the right of the label, such as "Forgot your password?". */
  aside?: ReactNode;
  children?: ReactNode;
}

export const inputLook =
  "h-12.5 w-full min-w-0 rounded-md border bg-deep px-4 transition-colors placeholder:text-muted hover:border-accent";

export function Field({ label, error, hint, aside, children, className = "", ...input }: FieldProps) {
  const id = useId();
  return (
    <div className={className}>
      <div className="mb-1.5 flex items-baseline justify-between gap-4 text-sm">
        <label htmlFor={id} className="font-semibold">
          {label}
        </label>
        {aside}
      </div>
      <div className="relative">
        <input
          id={id}
          required
          aria-invalid={error ? true : undefined}
          aria-describedby={error || hint ? `${id}-note` : undefined}
          className={`${inputLook} ${error ? "border-coral" : "border-edge"} ${children ? "pr-13" : ""}`}
          {...input}
        />
        {children}
      </div>
      <div id={`${id}-note`} aria-live="polite">
        {error ? (
          <Problem className="mt-2 text-sm">{error}</Problem>
        ) : (
          hint && <p className="mt-1.5 text-sm text-muted">{hint}</p>
        )}
      </div>
    </div>
  );
}

export function PasswordField(props: Omit<FieldProps, "type" | "children">) {
  const [visible, setVisible] = useState(false);
  const Icon = visible ? EyeOff : Eye;
  return (
    <Field {...props} type={visible ? "text" : "password"} autoCapitalize="none" spellCheck={false}>
      <button
        type="button"
        aria-label={visible ? "Hide password" : "Show password"}
        onClick={() => setVisible(!visible)}
        className="absolute inset-y-0 right-0 grid w-12 place-items-center text-muted transition-colors hover:text-accent-strong"
      >
        <Icon size={19} aria-hidden />
      </button>
    </Field>
  );
}

export function SubmitButton({ busy, children, className = "btn-primary w-full" }: { busy: boolean; children: ReactNode; className?: string }) {
  return (
    <button type="submit" disabled={busy} className={`btn h-12.5 ${className}`}>
      {busy && <LoaderCircle size={18} className="animate-spin" aria-hidden />}
      {children}
    </button>
  );
}
