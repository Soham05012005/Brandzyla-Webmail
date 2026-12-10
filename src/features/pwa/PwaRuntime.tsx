"use client";

import { createContext, useContext, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";

type InstallPromptEvent = Event & {
  prompt: () => Promise<unknown>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
};
type HomeScreenNavigator = Navigator & { standalone?: boolean };
type UpdateState = "none" | "available" | "activating" | "ready";

const OnlineContext = createContext(true);
const PwaContext = createContext<{
  install: (() => Promise<void>) | null;
  installNotice: string;
  installed: boolean;
  homeScreen: boolean;
  update: UpdateState;
}>({ install: null, installNotice: "", installed: false, homeScreen: false, update: "none" });

const displayMode = "(display-mode: standalone)";
const serverOnline = () => true;
const serverFalse = () => false;
const browserOnline = () => navigator.onLine;
const homeScreenCapability = () => typeof (navigator as HomeScreenNavigator).standalone === "boolean";
const isStandalone = () => window.matchMedia(displayMode).matches || (navigator as HomeScreenNavigator).standalone === true;
const subscribeStatic = () => () => {};

function subscribeOnline(notify: () => void) {
  window.addEventListener("online", notify);
  window.addEventListener("offline", notify);
  return () => {
    window.removeEventListener("online", notify);
    window.removeEventListener("offline", notify);
  };
}

function subscribeDisplayMode(notify: () => void) {
  const display = window.matchMedia(displayMode);
  display.addEventListener("change", notify);
  return () => display.removeEventListener("change", notify);
}

export function useOnline() {
  return useContext(OnlineContext);
}

export function usePwa() {
  return useContext(PwaContext);
}

export function ConnectivityNotice() {
  const online = useOnline();
  return <p className="pwa-network" role="status" hidden={online}>
    {online ? "" : "Your browser is offline. Sending is unavailable. Local demo drafts can still be edited."}
  </p>;
}

export function PwaRuntime({ children }: { children: ReactNode }) {
  const online = useSyncExternalStore(subscribeOnline, browserOnline, serverOnline);
  const standalone = useSyncExternalStore(subscribeDisplayMode, isStandalone, serverFalse);
  const homeScreen = useSyncExternalStore(subscribeStatic, homeScreenCapability, serverFalse);
  const [prompt, setPrompt] = useState<InstallPromptEvent | null>(null);
  const [installNotice, setInstallNotice] = useState("");
  const [installed, setInstalled] = useState(false);
  const [update, setUpdate] = useState<UpdateState>("none");
  const requestedInstall = useRef(false);

  useEffect(() => {
    function onInstallPrompt(event: Event) {
      event.preventDefault();
      if (!requestedInstall.current) setPrompt(event as InstallPromptEvent);
    }
    function onInstalled() {
      requestedInstall.current = true;
      setPrompt(null);
      setInstalled(true);
      setInstallNotice("");
    }
    window.addEventListener("beforeinstallprompt", onInstallPrompt);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onInstallPrompt);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !window.isSecureContext || !("serviceWorker" in navigator)) return;

    const manager = navigator.serviceWorker;
    let controller = manager.controller;
    let registration: ServiceWorkerRegistration | undefined;
    let installing: ServiceWorker | null = null;
    let activating: ServiceWorker | null = null;
    let lastCheck = Date.now();
    let disposed = false;

    function reportWaiting() {
      setUpdate((current) => {
        if (current === "activating") return current;
        if (registration?.waiting && manager.controller) return "available";
        return current === "available" ? "none" : current;
      });
    }

    function watchInstallation() {
      installing?.removeEventListener("statechange", reportWaiting);
      installing = registration?.installing ?? null;
      installing?.addEventListener("statechange", reportWaiting);
      reportWaiting();
    }

    function reportActivation() {
      if (activating?.state !== "activated") return;
      activating.removeEventListener("statechange", reportActivation);
      activating = null;
      setUpdate("ready");
    }

    function onControllerChange() {
      const next = manager.controller;
      if (controller && next && controller !== next) {
        activating?.removeEventListener("statechange", reportActivation);
        activating = next;
        activating.addEventListener("statechange", reportActivation);
        setUpdate("activating");
        reportActivation();
      }
      controller = next;
      reportWaiting();
    }

    function checkUpdate() {
      if (!registration || document.visibilityState !== "visible" || !navigator.onLine || Date.now() - lastCheck < 300_000) return;
      lastCheck = Date.now();
      void registration.update().catch(() => {});
    }

    function register() {
      void manager.register("/sw.js", { scope: "/", updateViaCache: "none" }).then((result) => {
        if (disposed) return;
        registration = result;
        registration.addEventListener("updatefound", watchInstallation);
        watchInstallation();
      }).catch(() => {
        // The ordinary website remains usable when installation is unavailable.
      });
    }

    manager.addEventListener("controllerchange", onControllerChange);
    document.addEventListener("visibilitychange", checkUpdate);
    if (document.readyState === "complete") register();
    else window.addEventListener("load", register, { once: true });
    return () => {
      disposed = true;
      manager.removeEventListener("controllerchange", onControllerChange);
      registration?.removeEventListener("updatefound", watchInstallation);
      installing?.removeEventListener("statechange", reportWaiting);
      activating?.removeEventListener("statechange", reportActivation);
      document.removeEventListener("visibilitychange", checkUpdate);
      window.removeEventListener("load", register);
    };
  }, []);

  async function install() {
    if (!prompt || requestedInstall.current) return;
    requestedInstall.current = true;
    setPrompt(null);
    try {
      await prompt.prompt();
      const { outcome } = await prompt.userChoice;
      if (outcome === "dismissed") setInstallNotice("Install prompt dismissed.");
    } catch {
      setInstallNotice("The browser could not open the install prompt.");
    }
  }

  return (
    <OnlineContext.Provider value={online}>
      <PwaContext.Provider value={{
        install: prompt && !standalone && !installed ? install : null,
        installNotice, installed: standalone || installed, homeScreen, update,
      }}>{children}</PwaContext.Provider>
    </OnlineContext.Provider>
  );
}

type UpdateReply = "applying" | "blocked" | "failed";

export async function applyWaitingUpdate(): Promise<UpdateReply> {
  if (!navigator.onLine || window.location.pathname !== "/help") return "failed";
  try {
    const registration = await navigator.serviceWorker.getRegistration();
    const waiting = registration?.waiting;
    if (!waiting || window.location.pathname !== "/help") return "failed";
    return await new Promise((resolve) => {
      const channel = new MessageChannel();
      function finish(reply: UpdateReply) {
        window.clearTimeout(timer);
        channel.port1.close();
        channel.port2.close();
        resolve(reply);
      }
      const timer = window.setTimeout(() => finish("failed"), 5000);
      channel.port1.onmessage = ({ data }) => finish(data === "applying" || data === "blocked" ? data : "failed");
      try {
        waiting.postMessage("brandzyla-apply-update", [channel.port2]);
      } catch {
        finish("failed");
      }
    });
  } catch {
    return "failed";
  }
}
