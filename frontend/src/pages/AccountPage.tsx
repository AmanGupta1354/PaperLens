import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";

import { changePassword, deleteAccount } from "../api";
import { HOME, useAuth } from "../auth";
import { leave } from "../components/AccountMenu";
import { PasswordField, SubmitButton } from "../components/Form";
import { Header, navLink } from "../components/Header";
import { Problem } from "../components/Problem";
import { SourceNote } from "../components/SourceNote";
import { MIN_PASSWORD, newPasswordProblem, useForm } from "../useForm";

function Part({ title, text, children }: { title: string; text: ReactNode; children: ReactNode }) {
  return (
    <section className="grid grid-cols-1 gap-x-[clamp(2rem,6vw,5rem)] gap-y-5 border-t border-line py-9 md:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
      <div>
        <h2 className="text-2xl">{title}</h2>
        <p className="mt-2 max-w-[42ch] text-[15px] text-muted">{text}</p>
      </div>
      <div className="max-w-[27rem]">{children}</div>
    </section>
  );
}

function NewPassword() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [done, setDone] = useState(false);
  const { form, busy, errors, submit } = useForm({ wrong_password: "current", weak_password: "next" }, async () => {
    setDone(false);
    await changePassword(current, next);
    setCurrent("");
    setNext("");
    setDone(true);
  });
  return (
    <form
      ref={form}
      noValidate
      className="grid gap-5"
      onSubmit={(event) =>
        void submit(event, { current: !current && "Enter your current password.", next: newPasswordProblem(next) })
      }
    >
      <PasswordField
        label="Current password"
        name="current"
        autoComplete="current-password"
        value={current}
        onChange={(event) => setCurrent(event.target.value)}
        error={errors.current}
      />
      <PasswordField
        label="New password"
        name="next"
        autoComplete="new-password"
        value={next}
        onChange={(event) => setNext(event.target.value)}
        error={errors.next}
        hint={`At least ${MIN_PASSWORD} characters.`}
      />
      <div className="flex flex-wrap items-center gap-4">
        <SubmitButton busy={busy} className="">
          Change password
        </SubmitButton>
        <div aria-live="polite">
          {errors.form && <Problem className="text-[15px]">{errors.form}</Problem>}
          {done && <p className="text-mint">Password changed.</p>}
        </div>
      </div>
    </form>
  );
}

function Goodbye() {
  const [asking, setAsking] = useState(false);
  const [password, setPassword] = useState("");
  const { form, busy, errors, submit } = useForm({ wrong_password: "password" }, async () => {
    await deleteAccount(password);
    window.location.assign("/");
  });
  if (!asking)
    return (
      <button type="button" className="btn btn-danger" onClick={() => setAsking(true)}>
        Delete my account
      </button>
    );
  return (
    <form
      ref={form}
      noValidate
      className="grid gap-5"
      onSubmit={(event) => void submit(event, { password: !password && "Enter your password." })}
    >
      <PasswordField
        label="Enter your password to delete everything"
        name="password"
        autoComplete="current-password"
        autoFocus
        value={password}
        onChange={(event) => setPassword(event.target.value)}
        error={errors.password}
      />
      <div aria-live="polite">{errors.form && <Problem className="text-[15px]">{errors.form}</Problem>}</div>
      <div className="flex flex-wrap gap-3">
        <SubmitButton busy={busy} className="btn-danger">
          Delete for good
        </SubmitButton>
        <button type="button" className="btn h-12.5" onClick={() => setAsking(false)}>
          Keep my account
        </button>
      </div>
    </form>
  );
}

export function AccountPage() {
  const { user } = useAuth();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    document.title = "Account | PaperLens";
  }, []);
  return (
    <>
      <Header>
        <Link to={HOME} className={navLink}>
          Your papers
        </Link>
      </Header>
      <main id="main" className="mx-auto w-full max-w-[72rem] px-[var(--side)] pt-6 pb-16">
        <h1 className="mb-9 text-[clamp(2.3rem,4vw,3.3rem)]">Account</h1>
        <Part title="Signed in" text={<span className="break-words">{user?.email}</span>}>
          <button type="button" className="btn" onClick={() => void leave().catch(() => setFailed(true))}>
            Sign out
          </button>
          {failed && (
            <Problem alert className="mt-3 text-[15px]">
              Signing out didn't work. Try again.
            </Problem>
          )}
        </Part>
        <Part title="Password" text="Changing it signs you out on every other device.">
          <NewPassword />
        </Part>
        <Part
          title="Delete account"
          text="This deletes your uploads, their reports, your questions and your email address. It can't be undone. Reports about arXiv papers stay, because everyone shares them."
        >
          <Goodbye />
        </Part>
        <SourceNote className="border-t border-line pt-6" />
      </main>
    </>
  );
}
