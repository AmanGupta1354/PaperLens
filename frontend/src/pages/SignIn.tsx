import { useState } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";

import { signIn, signUp } from "../api";
import { nextPage, useAuth } from "../auth";
import { AuthPage } from "../components/AuthPage";
import { Field, PasswordField, SubmitButton } from "../components/Form";
import { Problem } from "../components/Problem";
import { useConfig } from "../useConfig";
import { emailProblem, MIN_PASSWORD, newPasswordProblem, useForm } from "../useForm";

const PLACES = { bad_email: "email", email_taken: "email", weak_password: "password" };

/** Signs in, or creates an account when `isNew` is set. */
export function SignIn({ isNew = false }: { isNew?: boolean }) {
  const { user, setUser } = useAuth();
  const { config } = useConfig();
  const { search, state } = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { form, busy, errors, submit } = useForm(PLACES, async () =>
    setUser((await (isNew ? signUp : signIn)(email, password)).user),
  );

  if (user) return <Navigate to={user.confirmed ? nextPage(search) : "/confirm-email"} replace />;

  const closed = config?.sign_ups === false;
  if (isNew && closed)
    return (
      <AuthPage title="New accounts are closed" intro="The person who runs this PaperLens isn't taking new accounts at the moment.">
        <Link to={`/sign-in${search}`} className="btn btn-primary mt-7">
          Sign in instead
        </Link>
      </AuthPage>
    );

  return (
    <AuthPage
      title={isNew ? "Create your account" : "Sign in"}
      intro={
        isNew ? "Your papers, reports and questions stay in it, on any device." : "Then paste an arXiv link or upload a PDF."
      }
    >
      {state?.message && (
        <p role="status" className="mt-5 border-l-2 border-mint pl-3.5">
          {state.message}
        </p>
      )}
      <form
        ref={form}
        noValidate
        className="mt-7 grid gap-5"
        onSubmit={(event) =>
          void submit(event, {
            email: emailProblem(email),
            password: isNew ? newPasswordProblem(password) : !password && "Enter your password.",
          })
        }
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
        <PasswordField
          label="Password"
          name="password"
          autoComplete={isNew ? "new-password" : "current-password"}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password}
          hint={isNew ? `At least ${MIN_PASSWORD} characters. A few random words work well.` : undefined}
          aside={
            !isNew && (
              <Link to="/forgot-password" className="link">
                Forgot your password?
              </Link>
            )
          }
        />
        <div aria-live="polite">{errors.form && <Problem className="text-[15px]">{errors.form}</Problem>}</div>
        <SubmitButton busy={busy}>{isNew ? "Create account" : "Sign in"}</SubmitButton>
      </form>
      {!closed && (
        <p className="mt-6 text-muted">
          {isNew ? "Already have an account?" : "New to PaperLens?"}{" "}
          <Link to={`${isNew ? "/sign-in" : "/sign-up"}${search}`} className="link">
            {isNew ? "Sign in" : "Create an account"}
          </Link>
        </p>
      )}
    </AuthPage>
  );
}
