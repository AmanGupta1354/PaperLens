import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { forgotPassword, resetPassword } from "../api";
import { useAuth } from "../auth";
import { AuthPage } from "../components/AuthPage";
import { Field, PasswordField, SubmitButton } from "../components/Form";
import { Problem } from "../components/Problem";
import { useConfig } from "../useConfig";
import { emailProblem, MIN_PASSWORD, newPasswordProblem, useForm } from "../useForm";

const back = (
  <p className="mt-6">
    <Link to="/sign-in" className="link">
      Back to sign in
    </Link>
  </p>
);

export function ForgotPassword() {
  const { config } = useConfig();
  const [email, setEmail] = useState("");
  const [sentTo, setSentTo] = useState<string | null>(null);
  const { form, busy, errors, submit } = useForm({ bad_email: "email" }, async () => {
    await forgotPassword(email);
    setSentTo(email.trim());
  });

  if (sentTo)
    return (
      <AuthPage
        title="Check your email"
        intro={
          <p role="status">
            If <span className="break-words text-body">{sentTo}</span> has an account, a link to choose a new password is on
            its way. It works for 1 hour. Look in the spam folder too.
          </p>
        }
      >
        {back}
      </AuthPage>
    );
  if (config?.mail === false)
    return (
      <AuthPage
        title="Forgot your password?"
        intro="This PaperLens can't send emails yet. Ask the person who runs it for a reset link."
      >
        {back}
      </AuthPage>
    );
  return (
    <AuthPage title="Forgot your password?" intro="Enter your email address to get a link for a new one.">
      <form
        ref={form}
        noValidate
        className="mt-7 grid gap-5"
        onSubmit={(event) => void submit(event, { email: emailProblem(email) })}
      >
        <Field
          label="Email"
          name="email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={errors.email}
        />
        <div aria-live="polite">{errors.form && <Problem className="text-[15px]">{errors.form}</Problem>}</div>
        <SubmitButton busy={busy}>Send the link</SubmitButton>
      </form>
      {back}
    </AuthPage>
  );
}

export function ResetPassword() {
  const navigate = useNavigate();
  const { setUser } = useAuth();
  const token = useLocation().hash.slice(1);
  const [password, setPassword] = useState("");
  const { form, busy, errors, submit } = useForm({ weak_password: "password" }, async () => {
    await resetPassword(token, password);
    setUser(null);
    navigate("/sign-in", { replace: true, state: { message: "Your password is changed. Sign in with the new one." } });
  });

  if (!token)
    return (
      <AuthPage title="This link is incomplete" intro="Open the whole link from the email, or ask for a new one.">
        <Link to="/forgot-password" className="btn btn-primary mt-7">
          Get a new link
        </Link>
      </AuthPage>
    );
  return (
    <AuthPage title="Choose a new password" intro="You'll be signed out everywhere, then sign in with the new one.">
      <form
        ref={form}
        noValidate
        className="mt-7 grid gap-5"
        onSubmit={(event) => void submit(event, { password: newPasswordProblem(password) })}
      >
        <PasswordField
          label="New password"
          name="password"
          autoComplete="new-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password}
          hint={`At least ${MIN_PASSWORD} characters. A few random words work well.`}
        />
        <div aria-live="polite">{errors.form && <Problem className="text-[15px]">{errors.form}</Problem>}</div>
        <SubmitButton busy={busy}>Change password</SubmitButton>
      </form>
      {back}
    </AuthPage>
  );
}
