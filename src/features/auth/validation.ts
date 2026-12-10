import type { SignInCredentials } from "./types";

const emailPattern = /^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$/i;

export function isValidEmail(email: string): boolean {
  return email.length <= 254 && emailPattern.test(email);
}

export function validateCredentials({ email, password }: SignInCredentials) {
  const trimmedEmail = email.trim();
  return {
    email: !trimmedEmail ? "Enter your email address." :
      !isValidEmail(trimmedEmail) ? "Enter a valid email address." : undefined,
    password: !password.trim() ? "Enter a placeholder password." : undefined,
  };
}
