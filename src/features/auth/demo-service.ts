import { clearDemoSession, startDemoSession } from "./session";
import type { AuthService } from "./types";
import { validateCredentials } from "./validation";

export const demoAuthService: AuthService = {
  async signIn(credentials) {
    const errors = validateCredentials(credentials);
    if (errors.email || errors.password) throw new Error("Invalid demo input.");

    // Leave time for the local submitting state to be visible.
    await new Promise<void>((resolve) => window.setTimeout(resolve, 240));
    startDemoSession(credentials.email.trim());
  },

  async signOut() {
    clearDemoSession();
  },
};
