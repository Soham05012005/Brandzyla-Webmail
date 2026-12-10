"use client";

import Link from "next/link";
import { AuthFrame } from "./AuthFrame";
import { useRef, useState, type FormEvent } from "react";
import { Icon } from "@/components/ui/Icon";
import { demoAuthService } from "../demo-service";
import { useDemoRoute } from "../useDemoRoute";
import { validateCredentials } from "../validation";
import { SessionLoading } from "./SessionLoading";

function LoginForm() {
  const [errors, setErrors] = useState<ReturnType<typeof validateCredentials>>({ email: undefined, password: undefined });
  const [submitting, setSubmitting] = useState(false);
  const [submissionError, setSubmissionError] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showRecovery, setShowRecovery] = useState(false);
  const emailField = useRef<HTMLInputElement>(null);
  const passwordField = useRef<HTMLInputElement>(null);
  const inFlight = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;

    const emailInput = emailField.current;
    const passwordInput = passwordField.current;
    if (!emailInput || !passwordInput) return;
    const email = emailInput.value.trim();
    emailInput.value = email;
    const credentials = { email, password: passwordInput.value };
    const fieldErrors = validateCredentials(credentials);
    setErrors(fieldErrors);
    setSubmissionError("");
    if (fieldErrors.email || fieldErrors.password) {
      (fieldErrors.email ? emailInput : passwordInput).focus();
      return;
    }

    inFlight.current = true;
    setSubmitting(true);
    passwordInput.value = "";
    setShowPassword(false);
    try {
      await demoAuthService.signIn(credentials);
    } catch {
      setSubmissionError("Couldn’t start a demo session. Allow session storage and try again.");
    } finally {
      inFlight.current = false;
      setSubmitting(false);
    }
  }

  return (
    <form className="login-form" method="post" noValidate onSubmit={submit} aria-busy={submitting}>
      <div className="login-field">
        <label htmlFor="login-email">Email address</label>
        <input id="login-email" type="email" ref={emailField} autoComplete="email"
          placeholder="you@example.com" required readOnly={submitting} maxLength={254}
          aria-invalid={Boolean(errors.email)} aria-describedby={errors.email ? "login-email-error" : undefined}
          onChange={() => errors.email && setErrors((current) => ({ ...current, email: undefined }))} />
        {errors.email && <p id="login-email-error" className="login-error" role="alert">{errors.email}</p>}
      </div>
      <div className="login-field">
        <div className="login-field-heading">
          <label htmlFor="login-password">Password</label>
          <button type="button" className="login-recovery" aria-expanded={showRecovery} aria-controls="login-recovery"
            onClick={() => setShowRecovery(!showRecovery)}>Forgot password?</button>
        </div>
        <p id="login-recovery" hidden={!showRecovery} className="login-help">
          Password recovery will be available when the authentication service is connected.
        </p>
        <div className="login-password">
          <input id="login-password" type={showPassword ? "text" : "password"}
            ref={passwordField} autoComplete="off" placeholder="Enter a placeholder password"
            required readOnly={submitting} aria-invalid={Boolean(errors.password)}
            aria-describedby={errors.password ? "login-password-error" : undefined}
            onChange={() => errors.password && setErrors((current) => ({ ...current, password: undefined }))} />
          <button type="button" className="icon-button" aria-label={showPassword ? "Hide password" : "Show password"}
            onClick={() => setShowPassword(!showPassword)} disabled={submitting}>
            <Icon name={showPassword ? "eyeOff" : "eye"} size={18} />
          </button>
        </div>
        {errors.password && <p id="login-password-error" className="login-error" role="alert">{errors.password}</p>}
      </div>
      {submissionError && <p className="login-error" role="alert">{submissionError}</p>}
      <button type="submit" className="primary-button login-submit" disabled={submitting}>
        {submitting ? "Starting demo session…" : "Sign in"}
        {!submitting && <Icon name="forward" size={16} />}
      </button>
    </form>
  );
}

export function LoginScreen() {
  const { ready } = useDemoRoute("/login");
  if (!ready) return <SessionLoading />;

  return (
    <AuthFrame title="Sign in" demoText="Use a valid email and any non-empty placeholder password. This browser-only session does not verify credentials.">
      <LoginForm />
      <p className="auth-switch">New to Brandzyla Mail? <Link href="/signup">Create an account</Link></p>
    </AuthFrame>
  );
}
