import { useRef, type PointerEvent } from "react";

type DividerProps = {
  panel: "sidebar" | "list";
  value: number;
  min: number;
  max: number;
  onPreview: (value: number | null) => void;
  onCommit: (value: number) => void;
  onReset: () => void;
};

export function PanelDivider({ panel, value, min, max, onPreview, onCommit, onReset }: DividerProps) {
  const drag = useRef<{ pointerId: number; x: number; initial: number; value: number } | null>(null);
  const label = panel === "sidebar" ? "Resize sidebar" : "Resize email list";
  const clamp = (next: number) => Math.max(min, Math.min(max, next));

  function stop(event: PointerEvent<HTMLDivElement>, commit: boolean) {
    const current = drag.current;
    if (!current || current.pointerId !== event.pointerId) return;
    drag.current = null;
    onPreview(null);
    if (commit && current.value !== current.initial) onCommit(clamp(current.value));
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
  }

  return <div className={"panel-divider panel-divider-" + panel} role="separator" aria-label={label}
    aria-orientation="vertical" aria-valuemin={min} aria-valuemax={max} aria-valuenow={value}
    aria-valuetext={value + " pixels"} aria-controls={panel === "sidebar" ? "mail-navigation" : "mail-message-list"} tabIndex={0}
    title={label + " · Double-click to reset"}
    onPointerDown={(event) => {
      if (!event.isPrimary || event.button !== 0 || drag.current || max <= min) return;
      event.preventDefault();
      event.currentTarget.focus({ preventScroll: true });
      event.currentTarget.setPointerCapture(event.pointerId);
      drag.current = { pointerId: event.pointerId, x: event.clientX, initial: value, value };
      onPreview(value);
    }}
    onPointerMove={(event) => {
      if (drag.current?.pointerId !== event.pointerId || !event.currentTarget.hasPointerCapture(event.pointerId)) return;
      drag.current.value = clamp(drag.current.initial + event.clientX - drag.current.x);
      onPreview(drag.current.value);
    }}
    onPointerUp={(event) => stop(event, true)}
    onPointerCancel={(event) => stop(event, false)}
    onLostPointerCapture={(event) => stop(event, false)}
    onDoubleClick={onReset}
    onKeyDown={(event) => {
      const next = { ArrowLeft: value - 12, ArrowRight: value + 12, Home: min, End: max }[event.key];
      if (next === undefined) return;
      event.preventDefault();
      const width = clamp(next);
      if (width !== value) onCommit(width);
    }} />;
}
