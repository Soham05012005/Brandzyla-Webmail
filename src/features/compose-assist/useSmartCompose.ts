import { useEffect, useEffectEvent, useRef, useState, type RefObject } from "react";
import { httpProvider, type SuggestionProvider } from "./provider";
import { atLineEnd, caretBeforeGhost, collapsedCaret, findGhost, ghostSelector, removeGhosts, showGhost, textBefore } from "./ghost";
import { cleanSuggestion, consumeGhost, defaultWords, hasWord, maxPrefix, maxSubject } from "./text";

const pause = 120;
const modifierKeys = new Set(["Shift", "Control", "Alt", "Meta", "CapsLock", "AltGraph"]);
const editingKeys = new Set(["Backspace", "Delete", "Enter", "Process", "Dead", "Unidentified"]);

type Options = {
  editor: RefObject<HTMLDivElement | null>;
  enabled: boolean;
  getSubject: () => string;
  /** Called after an accepted suggestion was inserted without a native input event. */
  onInsert: () => void;
  provider?: SuggestionProvider;
};

/**
 * Gmail-style Smart Compose for a contentEditable editor. Returns whether a suggestion is showing and a
 * check that lets the host dialog ignore the Escape press that just dismissed one.
 */
export function useSmartCompose({ editor, enabled, getSubject, onInsert, provider = httpProvider }: Options) {
  const [suggesting, setSuggesting] = useState(false);
  const escapedAt = useRef(-Infinity);
  const subject = useEffectEvent(getSubject);
  const inserted = useEffectEvent(onInsert);

  useEffect(() => {
    const root = editor.current;
    if (!enabled || !root) return;
    const field = root;

    let timer: number | undefined;
    let controller: AbortController | undefined;
    let sequence = 0;
    let composing = false;
    let accepting = false;
    let pressingGhost = false;
    let typed: string | null = null;
    let ghost: { element: HTMLElement; text: string } | null = null;

    function cancelRequest() {
      window.clearTimeout(timer);
      controller?.abort();
      controller = undefined;
      sequence++;
    }

    function clearGhost() {
      removeGhosts(field);
      ghost = null;
      setSuggesting(false);
    }

    function context() {
      if (composing || !navigator.onLine || document.activeElement !== field || !field.getClientRects().length) return null;
      const caret = collapsedCaret(field);
      if (!caret || !atLineEnd(field, caret)) return null;
      const prefix = textBefore(field, caret).slice(-maxPrefix);
      if (!hasWord(prefix) || prefix.endsWith("\n")) return null;
      return { caret, prefix };
    }

    function schedule() {
      cancelRequest();
      timer = window.setTimeout(async () => {
        const current = context();
        if (!current) return;
        const request = new AbortController();
        const id = ++sequence;
        controller = request;
        const text = await provider.suggest(
          { prefix: current.prefix, subject: subject().trim().slice(0, maxSubject) || null, maxWords: defaultWords },
          request.signal,
        ).catch(() => null);
        if (request.signal.aborted || id !== sequence) return;
        const latest = context();
        const suggestion = cleanSuggestion(text, current.prefix);
        // Drop the answer if the text or caret moved while the request was in flight.
        if (!latest || !suggestion || latest.prefix !== current.prefix) return;
        ghost = { element: showGhost(field, latest.caret, suggestion), text: suggestion };
        setSuggesting(true);
      }, pause);
    }

    function accept() {
      if (!ghost?.element.isConnected) return;
      const { text } = ghost;
      cancelRequest();
      clearGhost();
      accepting = true;
      let done = false;
      try {
        done = document.execCommand("insertText", false, text);
      } catch {
        done = false;
      }
      if (!done) {
        const selection = window.getSelection();
        const range = selection?.rangeCount ? selection.getRangeAt(0) : null;
        if (selection && range && field.contains(range.startContainer)) {
          const node = document.createTextNode(text);
          range.insertNode(node);
          range.setStart(node, node.length);
          range.collapse(true);
          selection.removeAllRanges();
          selection.addRange(range);
          inserted();
        }
      }
      accepting = false;
    }

    function atGhost() {
      const caret = collapsedCaret(field);
      return Boolean(ghost && caret && caretBeforeGhost(ghost.element, caret));
    }

    function onKeyDown(event: KeyboardEvent) {
      if (ghost && !ghost.element.isConnected) ghost = null;
      if (!ghost || event.isComposing || modifierKeys.has(event.key)) return;
      const plain = !event.ctrlKey && !event.metaKey && !event.altKey && !event.shiftKey;
      if (event.key === "Tab" && plain) {
        event.preventDefault();
        event.stopPropagation();
        accept();
      } else if (event.key === "ArrowRight" && plain && atGhost()) {
        event.preventDefault();
        accept();
      } else if (event.key === "Escape") {
        // Dismiss only; the compose dialog must stay open for this press.
        event.preventDefault();
        event.stopPropagation();
        escapedAt.current = performance.now();
        cancelRequest();
        clearGhost();
      } else if (event.ctrlKey || event.metaKey || event.altKey || (!editingKeys.has(event.key) && event.key.length > 1)) {
        cancelRequest();
        clearGhost();
      }
    }

    function onBeforeInput(event: InputEvent) {
      if (event.isComposing) return;
      cancelRequest();
      typed = ghost && event.inputType === "insertText" && event.data ? event.data : null;
    }

    function onInput(event: Event) {
      if (accepting) return;
      if ((event as InputEvent).isComposing || composing) {
        clearGhost();
        return;
      }
      const character = typed;
      typed = null;
      if (ghost && character && atGhost()) {
        const rest = consumeGhost(ghost.text, character);
        if (rest) {
          ghost.text = rest;
          ghost.element.dataset.suggestion = rest;
          return;
        }
      }
      clearGhost();
      schedule();
    }

    function onSelectionChange() {
      if (!ghost || pressingGhost || accepting) return;
      if (!ghost.element.isConnected || !atGhost()) clearGhost();
    }

    function onPointerDown(event: PointerEvent) {
      if (!(event.target instanceof Element) || !event.target.closest(ghostSelector)) return;
      pressingGhost = true;
      event.preventDefault();
    }

    function onPointerUp(event: PointerEvent) {
      if (!pressingGhost) return;
      pressingGhost = false;
      if (event.target instanceof Element && event.target.closest(ghostSelector)) {
        field.focus();
        accept();
      } else if (!atGhost()) clearGhost();
    }

    function dismiss() {
      pressingGhost = false;
      cancelRequest();
      if (ghost || findGhost(field)) clearGhost();
    }

    const start = () => { composing = true; dismiss(); };
    const end = () => { composing = false; schedule(); };

    field.addEventListener("keydown", onKeyDown);
    field.addEventListener("beforeinput", onBeforeInput);
    field.addEventListener("input", onInput);
    field.addEventListener("compositionstart", start);
    field.addEventListener("compositionend", end);
    field.addEventListener("pointerdown", onPointerDown);
    field.addEventListener("pointerup", onPointerUp);
    field.addEventListener("pointercancel", dismiss);
    for (const name of ["blur", "paste", "cut", "copy", "drop", "dragstart"]) field.addEventListener(name, dismiss);
    document.addEventListener("selectionchange", onSelectionChange);
    window.addEventListener("offline", dismiss);
    return () => {
      field.removeEventListener("keydown", onKeyDown);
      field.removeEventListener("beforeinput", onBeforeInput);
      field.removeEventListener("input", onInput);
      field.removeEventListener("compositionstart", start);
      field.removeEventListener("compositionend", end);
      field.removeEventListener("pointerdown", onPointerDown);
      field.removeEventListener("pointerup", onPointerUp);
      field.removeEventListener("pointercancel", dismiss);
      for (const name of ["blur", "paste", "cut", "copy", "drop", "dragstart"]) field.removeEventListener(name, dismiss);
      document.removeEventListener("selectionchange", onSelectionChange);
      window.removeEventListener("offline", dismiss);
      dismiss();
      setSuggesting(false);
    };
  }, [editor, enabled, provider]);

  return {
    suggesting,
    /** Remove any ghost now, e.g. before a formatting command. */
    dismiss: () => { if (editor.current) removeGhosts(editor.current); setSuggesting(false); },
    /** True for a moment after Escape dismissed a suggestion, so the dialog can ignore that press. */
    escapeHandled: () => performance.now() - escapedAt.current < 150,
  };
}
