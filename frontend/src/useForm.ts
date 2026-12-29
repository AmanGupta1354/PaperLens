import { useRef, useState, type FormEvent } from "react";

import { ApiError, messageOf } from "./api";

/** The code of an API error that belongs to one field, and the name of that field. */
type Places = Record<string, string>;

/** Sends a form once at a time, and puts each error next to the field it's about. */
export function useForm(places: Places, send: () => Promise<void>) {
  const form = useRef<HTMLFormElement>(null);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  function show(next: Record<string, string>) {
    setErrors(next);
    const field = Object.keys(next)[0];
    form.current?.querySelector<HTMLInputElement>(`[name="${field}"]`)?.focus();
  }

  async function submit(event: FormEvent, problems: Record<string, string | false> = {}) {
    event.preventDefault();
    if (busy) return;
    const found = Object.fromEntries(Object.entries(problems).filter(([, problem]) => problem)) as Record<string, string>;
    if (Object.keys(found).length) return show(found);
    setErrors({});
    setBusy(true);
    try {
      await send();
    } catch (reason) {
      show({ [(reason instanceof ApiError && places[reason.code]) || "form"]: messageOf(reason) });
    }
    setBusy(false);
  }

  return { form, busy, errors, submit };
}

export const MIN_PASSWORD = 10;
export const emailProblem = (email: string) =>
  !/^\S+@\S+\.\S+$/.test(email.trim()) && "Enter a full email address, such as name@example.com.";
export const newPasswordProblem = (password: string) =>
  password.length < MIN_PASSWORD && `Use at least ${MIN_PASSWORD} characters.`;
