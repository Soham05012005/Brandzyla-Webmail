import { useState, useSyncExternalStore } from "react";
import { defaultWidths, layoutRecord, panelLimits, type PanelWidths } from "@/features/preferences/model";
import { useLocalRecord } from "@/features/preferences/useLocalRecord";

function subscribe(onChange: () => void) {
  window.addEventListener("resize", onChange);
  return () => window.removeEventListener("resize", onChange);
}
const browserWidth = () => document.documentElement.clientWidth;
const serverWidth = () => 1440;

export function usePanelLayout(email: string, collapsed: boolean, readerOpen: boolean) {
  const layout = useLocalRecord(layoutRecord(email));
  const width = useSyncExternalStore(subscribe, browserWidth, serverWidth);
  const [preview, setPreview] = useState<{ panel: keyof PanelWidths; width: number } | null>(null);
  if (preview && (width < 768 || (preview.panel === "list" ? !readerOpen : collapsed))) setPreview(null);
  const readerMinimum = Math.min(width > 1100 ? 320 : 255, Math.max(248, width - panelLimits.sidebar.min - panelLimits.list.min));
  const available = width - readerMinimum;
  const sidebarMax = Math.max(panelLimits.sidebar.min, Math.min(panelLimits.sidebar.max, available - panelLimits.list.min));
  const sidebar = collapsed ? 65 : Math.min(preview?.panel === "sidebar" ? preview.width : layout.value.sidebar, sidebarMax);
  const listMax = Math.max(panelLimits.list.min, Math.min(panelLimits.list.max, available - sidebar));
  const list = Math.min(preview?.panel === "list" ? preview.width : layout.value.list, listMax);

  function divider(panel: keyof PanelWidths) {
    return {
      panel,
      value: panel === "sidebar" ? sidebar : list,
      min: panelLimits[panel].min,
      max: panel === "sidebar" ? Math.min(sidebarMax, available - list) : listMax,
      onPreview: (value: number | null) => setPreview(value === null ? null : { panel, width: value }),
      onCommit: (value: number) => layout.save((current) => ({ ...current, [panel]: Math.round(value) })),
      onReset: () => layout.save((current) => ({ ...current, [panel]: defaultWidths[panel] })),
    };
  }

  return { sidebar, list, divider, issue: layout.issue, dragging: Boolean(preview) };
}
