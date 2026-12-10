import { isValidEmail } from "./validation";

const sessionKey = "brandzyla.demo.email";
const sessionChanged = "brandzyla:demo-session-changed";

// This tab-local identity drives demo navigation. It is not an authorization boundary.
export function readDemoSession(): string | null {
  try {
    const email = window.sessionStorage.getItem(sessionKey)?.trim();
    return email && isValidEmail(email) ? email : null;
  } catch {
    return null;
  }
}

export function discardInvalidDemoSession() {
  try {
    const storage = window.sessionStorage;
    const stored = storage.getItem(sessionKey);
    if (stored !== null && !isValidEmail(stored.trim())) storage.removeItem(sessionKey);
  } catch {
    // Navigation can continue signed out when storage is unavailable.
  }
}

export function subscribeToDemoSession(onChange: () => void) {
  window.addEventListener(sessionChanged, onChange);
  window.addEventListener("pageshow", onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(sessionChanged, onChange);
    window.removeEventListener("pageshow", onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function startDemoSession(email: string) {
  window.sessionStorage.setItem(sessionKey, email);
  window.dispatchEvent(new Event(sessionChanged));
}

export function clearDemoSession() {
  window.sessionStorage.removeItem(sessionKey);
  window.dispatchEvent(new Event(sessionChanged));
}
