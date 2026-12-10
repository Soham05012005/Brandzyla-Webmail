import { preferencesRecord } from "@/features/preferences/model";
import { decodeLocalRecord, writeLocalRecord } from "@/features/preferences/localRecord";
import { startDemoSession } from "./session";
import { isValidEmail } from "./validation";

export type RegistrationFields = {
  name: string;
  email: string;
  password: string;
  confirmation: string;
};

export interface RegistrationService {
  register(fields: RegistrationFields): Promise<void>;
}

export function validateRegistration({ name, email, password, confirmation }: RegistrationFields) {
  return {
    name: !name.trim() || name.trim().length > 80 ? "Enter a name of up to 80 characters." : "",
    email: !isValidEmail(email.trim()) ? "Enter a valid work email address." : "",
    password: password.trim().length < 8 ? "Use at least 8 characters for your demo password." : "",
    confirmation: !confirmation || confirmation !== password ? "Enter the same password again." : "",
  };
}

export const demoRegistrationService: RegistrationService = {
  async register(fields) {
    if (Object.values(validateRegistration(fields)).some(Boolean)) throw new Error("Invalid demo registration.");
    await new Promise<void>((resolve) => window.setTimeout(resolve, 240));
    const email = fields.email.trim();
    const record = preferencesRecord(email);
    const original = window.localStorage.getItem(record.key);
    const { value, writable, issue } = decodeLocalRecord(record, original);
    if (!writable) throw new Error(issue);
    writeLocalRecord(record, { ...value, displayName: fields.name.trim() });
    try {
      startDemoSession(email);
    } catch (error) {
      if (original === null) window.localStorage.removeItem(record.key);
      else window.localStorage.setItem(record.key, original);
      throw error;
    }
  },
};
