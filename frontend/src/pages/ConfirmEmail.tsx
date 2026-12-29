import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";

import { confirmEmail, resendConfirmation } from "../api";
import { HOME, useAuth } from "../auth";
import { leave } from "../components/AccountMenu";
import { AuthPage } from "../components/AuthPage";
import { SubmitButton } from "../components/Form";
import { Problem } from "../components/Problem";
import { useForm } from "../useForm";

/** Opened from the email, or shown right after signing up. */
export function ConfirmEmail() {
  const token = useLocation().hash.slice(1);
  return token ? <OpenedLink key={token} token={token} /> : <Waiting />;
}

/** It takes a click, because some mail programs open every link by themselves and would use it up. */
function OpenedLink({ token }: { token: string }) {
  const navigate = useNavigate();
  const { user, setUser } = useAuth();
  const { form, busy, errors, submit } = useForm({}, async () => {
    await confirmEmail(token);
    if (user) {
      setUser({ ...user, confirmed: true });
      navigate(HOME, { replace: true });
    } else navigate("/sign-in", { replace: true, state: { message: "Your email address is confirmed. You can sign in now." } });
  });
  return (
    <AuthPage title="One last step" intro="Confirm that this email address is yours.">
      <form ref={form} className="mt-7" onSubmit={(event) => void submit(event)}>
        <SubmitButton busy={busy}>Confirm my email address</SubmitButton>
        <div aria-live="polite">{errors.form && <Problem className="mt-4 text-[15px]">{errors.form}</Problem>}</div>
      </form>
      {errors.form && (
        <Link to={user ? "/confirm-email" : "/sign-in"} className="link mt-5 inline-block">
          {user ? "Get a new link" : "Sign in"}
        </Link>
      )}
    </AuthPage>
  );
}

function Waiting() {
  const { user, setUser } = useAuth();
  const [again, setAgain] = useState(false);
  const { form, busy, errors, submit } = useForm({}, async () => {
    setAgain(false);
    const { confirmed } = await resendConfirmation();
    if (confirmed && user) setUser({ ...user, confirmed });
    setAgain(true);
  });

  if (user === null) return <Navigate to="/sign-in" replace />;
  if (user?.confirmed) return <Navigate to={HOME} replace />;
  return (
    <AuthPage
      title="Check your email"
      intro={
        <p>
          A link is on its way to <span className="break-words text-body">{user?.email}</span>. Open it to confirm your address.
          It works for 24 hours. Look in the spam folder too.
        </p>
      }
    >
      <form ref={form} className="mt-7 flex flex-wrap gap-3" onSubmit={(event) => void submit(event)}>
        <SubmitButton busy={busy} className="">
          Send it again
        </SubmitButton>
        <button type="button" className="btn h-12.5" onClick={() => void leave()}>
          Use another address
        </button>
      </form>
      <div aria-live="polite" className="mt-4">
        {errors.form && <Problem className="text-[15px]">{errors.form}</Problem>}
        {again && !errors.form && <p>Sent. Only the newest link works.</p>}
      </div>
    </AuthPage>
  );
}
