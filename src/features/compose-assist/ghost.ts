// DOM helpers for the ghost text.
//
// The ghost is an empty, non-editable <span data-compose-ghost>. Its words live in a data attribute and are
// painted by CSS (`::after { content: attr(data-suggestion) }`), so they are generated content: never part of
// textContent or innerText, and never in the saved draft. editorText/editorHtml below are the only way
// ComposeWindow reads the editor; they also strip any ghost element, as a second guard.
export const ghostSelector = "[data-compose-ghost]";
const blockTags = new Set(["DIV", "P", "LI", "UL", "OL", "BLOCKQUOTE", "H1", "H2", "H3", "H4", "H5", "H6", "PRE"]);

export const findGhost = (root: HTMLElement) => root.querySelector<HTMLElement>(ghostSelector);

export function removeGhosts(root: HTMLElement) {
  for (const ghost of root.querySelectorAll(ghostSelector)) ghost.remove();
}

/** Plain text of the editor for drafts and sending. */
export function editorText(root: HTMLElement) {
  // The ghost never holds text, but if it ever did, drop it rather than save it.
  for (const ghost of root.querySelectorAll(ghostSelector)) if (ghost.textContent) ghost.remove();
  return root.innerText;
}

/** Editor HTML for drafts and sending, read from a copy so a visible ghost stays on screen. */
export function editorHtml(root: HTMLElement) {
  const copy = root.cloneNode(true) as HTMLElement;
  removeGhosts(copy);
  return copy.innerHTML;
}

export function collapsedCaret(root: HTMLElement): Range | null {
  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0 || !selection.isCollapsed) return null;
  const range = selection.getRangeAt(0);
  const container = range.startContainer;
  if (!root.contains(container)) return null;
  const element = container instanceof Element ? container : container.parentElement;
  return element?.closest(ghostSelector) ? null : range;
}

/** True when nothing but the end of the line follows the caret. */
export function atLineEnd(root: HTMLElement, caret: Range) {
  const { startContainer: container, startOffset: offset } = caret;
  if (container.nodeType === Node.TEXT_NODE && offset < (container as Text).length) return false;

  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  if (container.nodeType === Node.TEXT_NODE || offset === 0) walker.currentNode = container;
  else {
    let previous: Node = container.childNodes[offset - 1];
    while (previous.lastChild) previous = previous.lastChild;
    walker.currentNode = previous;
  }
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.nodeType === Node.TEXT_NODE) {
      if ((node as Text).length > 0) return false;
    } else if (node.nodeName === "BR" || blockTags.has(node.nodeName)) return true;
  }
  return true;
}

/** Plain text before the caret, with a newline at every line break. */
export function textBefore(root: HTMLElement, caret: Range) {
  const span = document.createRange();
  span.setStart(root, 0);
  span.setEnd(caret.startContainer, caret.startOffset);
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  let text = "";
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!span.intersectsNode(node)) break;
    if (node.nodeType === Node.TEXT_NODE) {
      const data = (node as Text).data;
      text += node === span.endContainer ? data.slice(0, span.endOffset) : data;
    } else if (node.nodeName === "BR") text += "\n";
    else if (blockTags.has(node.nodeName) && text && !text.endsWith("\n")) text += "\n";
  }
  return text;
}

/** Inserts the ghost directly after the caret without moving the caret or splitting text. */
export function showGhost(root: HTMLElement, caret: Range, suggestion: string) {
  removeGhosts(root);
  const ghost = document.createElement("span");
  ghost.setAttribute("data-compose-ghost", "");
  ghost.setAttribute("aria-hidden", "true");
  ghost.contentEditable = "false";
  ghost.className = "compose-ghost";
  ghost.dataset.suggestion = suggestion;
  const { startContainer: container, startOffset: offset } = caret;
  if (container.nodeType === Node.TEXT_NODE) container.parentNode?.insertBefore(ghost, container.nextSibling);
  else container.insertBefore(ghost, container.childNodes[offset] ?? null);
  return ghost;
}

/** True when the caret sits directly before the ghost. */
export function caretBeforeGhost(ghost: HTMLElement, caret: Range) {
  const start = document.createRange();
  start.setStartBefore(ghost);
  start.collapse(true);
  if (caret.compareBoundaryPoints(Range.START_TO_START, start) > 0) return false;
  const between = document.createRange();
  between.setStart(caret.startContainer, caret.startOffset);
  between.setEnd(start.startContainer, start.startOffset);
  return between.toString() === "";
}
