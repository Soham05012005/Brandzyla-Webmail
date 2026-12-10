"use client";

import { useRouter } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";
import { discardInvalidDemoSession, readDemoSession, subscribeToDemoSession } from "./session";
import type { WorkspaceRoute } from "@/components/layout/workspace-routes";

function serverSession() {
  return undefined;
}

export function useDemoRoute(route: "/login" | "/signup" | "/mail" | WorkspaceRoute) {
  const router = useRouter();
  const email = useSyncExternalStore<string | null | undefined>(
    subscribeToDemoSession, readDemoSession, serverSession,
  );
  const publicRoute = route === "/login" || route === "/signup";
  const destination = email === undefined ? null : email ? (publicRoute ? "/mail" : route) : (publicRoute ? route : "/login");

  useEffect(() => {
    if (email === null) discardInvalidDemoSession();
    if (destination && destination !== route) router.replace(destination);
  }, [destination, email, route, router]);

  return { email, ready: destination === route };
}
