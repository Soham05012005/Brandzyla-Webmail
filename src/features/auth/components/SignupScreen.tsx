"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";
import { Icon } from "@/components/ui/Icon";
import { demoRegistrationService, validateRegistration, type RegistrationFields } from "../registration";
import { useDemoRoute } from "../useDemoRoute";
import { AuthFrame } from "./AuthFrame";
import { SessionLoading } from "./SessionLoading";

const fields = [
  { name: "name", label: "Full name", type: "text", autocomplete: "name", max: 80 },
  { name: "email", label: "Work email", type: "email", autocomplete: "email", max: 254 },
  { name: "password", label: "Password", type: "password", autocomplete: "new-password", max: 128 },
  { name: "confirmation", label: "Confirm password", type: "password", autocomplete: "new-password", max: 128 },
] as const;

export function SignupScreen() {
  const { ready } = useDemoRoute("/signup");
  const [errors, setErrors] = useState<Partial<RegistrationFields>>({});
  const [visible, setVisible] = useState(false);
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState("");
  const inFlight = useRef(false);
  if (!ready) return <SessionLoading />;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const form = event.currentTarget;
    // Keep demo inputs out of native form submission while reading them locally.
    const input = (name: keyof RegistrationFields) => form.querySelector<HTMLInputElement>("#signup-" + name);
    const password = input("password");
    const confirmation = input("confirmation");
    const credentials: RegistrationFields = {
      name: input("name")?.value ?? "",
      email: input("email")?.value ?? "",
      password: password?.value ?? "",
      confirmation: confirmation?.value ?? "",
    };
    const nextErrors = validateRegistration(credentials);
    setErrors(nextErrors);
    setFailure("");
    const invalid = fields.find(({ name }) => nextErrors[name]);
    if (invalid) {
      input(invalid.name)?.focus();
      return;
    }
    inFlight.current = true;
    setPending(true);
    setVisible(false);
    if (password) password.value = "";
    if (confirmation) confirmation.value = "";
    try {
      await demoRegistrationService.register(credentials);
    } catch {
      setFailure("Couldn’t start your demo account. Check browser storage or try another demo email.");
    } finally {
      inFlight.current = false;
      setPending(false);
    }
  }

  return <AuthFrame title="Create an account" demoText="Try Brandzyla Mail with a local demo account. Use a placeholder password. No server account is created.">
    <form className="login-form signup-form" method="post" noValidate onSubmit={submit} aria-busy={pending}>
      {fields.map(({ name, label, type, autocomplete, max }) => (
        <div key={name} className="login-field">
          <label htmlFor={"signup-" + name}>{label}</label>
          <div className={name === "password" ? "login-password" : undefined}>
            <input id={"signup-" + name} type={visible && type === "password" ? "text" : type}
              required readOnly={pending} maxLength={max} autoComplete={autocomplete}
              aria-invalid={Boolean(errors[name])}
              aria-describedby={errors[name] ? "signup-error-" + name : name === "password" ? "signup-password-help" : undefined}
              onChange={() => errors[name] && setErrors((current) => ({ ...current, [name]: undefined }))} />
            {name === "password" && <button type="button" className="icon-button" disabled={pending}
              aria-label={visible ? "Hide passwords" : "Show passwords"} onClick={() => setVisible(!visible)}>
              <Icon name={visible ? "eyeOff" : "eye"} size={18} />
            </button>}
          </div>
          {name === "password" && <p className="login-help" id="signup-password-help">Use at least 8 characters. Choose a password you don’t use elsewhere.</p>}
          {errors[name] && <p id={"signup-error-" + name} className="login-error" role="alert">{errors[name]}</p>}
        </div>
      ))}
      {failure && <p className="login-error" role="alert">{failure}</p>}
      <button className="primary-button login-submit" type="submit" disabled={pending}>
        {pending ? "Starting demo account…" : "Create demo account"}
      </button>
    </form>
    <p className="auth-switch">Already have an account? <Link href="/login">Sign in</Link></p>
  </AuthFrame>;
}
