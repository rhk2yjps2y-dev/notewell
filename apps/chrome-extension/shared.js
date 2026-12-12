// Shared by the side panel and the background worker.
//
// Patient data lives only in chrome.storage.session: it is kept in memory, never written to
// disk, cleared when the browser closes, and unreadable by web pages or content scripts.

export const DEFAULT_SERVER = "http://127.0.0.1:47321";

// Split a note into its sections. Templates put each heading on its own line in capitals
// ("SUBJECTIVE", "PLAN OF CARE"), sometimes with markdown marks or a trailing colon.
export function splitSections(note) {
  const sections = [];
  let current = null;
  for (const raw of (note || "").split("\n")) {
    const line = raw.trim();
    const heading = line.replace(/^#+\s*|\*\*/g, "").replace(/:$/, "").trim();
    if (heading && heading.length <= 60 && /[A-Z]/.test(heading) && heading === heading.toUpperCase() && !/^[-*•\d]/.test(heading)) {
      current = { title: heading, body: [] };
      sections.push(current);
    } else if (current) {
      current.body.push(raw);
    } else if (line) {
      current = { title: "", body: [raw] };
      sections.push(current);
    }
  }
  return sections
    .map((s) => ({ title: s.title, text: s.body.join("\n").replace(/^\n+|\s+$/g, "") }))
    .filter((s) => s.title || s.text);
}

export function titleCase(heading) {
  return heading.toLowerCase().replace(/(^|[\s/(])([a-z])/g, (_, a, b) => a + b.toUpperCase())
    .replace(/ (Of|And|To|For|The)\b/g, (w) => w.toLowerCase())
    .replace(/\b(Pt|Hep|Rom|Dap|H&p)\b/g, (w) => w.toUpperCase());
}

// The functions below run inside the web page (an EMR) via chrome.scripting.executeScript,
// so each must be self-contained.

export function probeFrame() {
  let el = document.activeElement;
  while (el && el.shadowRoot && el.shadowRoot.activeElement) el = el.shadowRoot.activeElement;
  const text = !!el && (el.tagName === "TEXTAREA" ||
    (el.tagName === "INPUT" && /^(text|search|)$/i.test(el.getAttribute("type") || "")));
  const editable = !!el && ((text && !el.readOnly && !el.disabled) || el.isContentEditable);
  return { editable, focused: document.hasFocus() };
}

// Insert `text` at the cursor of the frame's focused text box, the way typing would, so the
// page's own scripts notice the change. Returns true if it inserted.
export function insertIntoFocusedField(text) {
  let el = document.activeElement;
  while (el && el.shadowRoot && el.shadowRoot.activeElement) el = el.shadowRoot.activeElement;
  if (!el) return false;
  const isText = el.tagName === "TEXTAREA" ||
    (el.tagName === "INPUT" && /^(text|search|)$/i.test(el.getAttribute("type") || ""));
  if (isText) {
    if (el.readOnly || el.disabled) return false;
    el.focus();
    const start = el.selectionStart ?? el.value.length;
    const end = el.selectionEnd ?? el.value.length;
    el.setRangeText(text, start, end, "end");
    el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  }
  if (el.isContentEditable) {
    el.focus();
    // execCommand keeps the page's undo history and rich-text editors in step.
    if (document.execCommand("insertText", false, text)) return true;
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return false;
    const range = sel.getRangeAt(0);
    range.deleteContents();
    range.insertNode(document.createTextNode(text));
    range.collapse(false);
    el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
    return true;
  }
  return false;
}

// Insert into the frame of the tab whose text box was selected last. Throws if the extension
// may not run on the page (no permission for the site).
export async function insertIntoTab(tabId, text, frameId) {
  let target = frameId;
  if (target === undefined) {
    const probes = await chrome.scripting.executeScript({ target: { tabId, allFrames: true }, func: probeFrame });
    const editable = probes.filter((p) => p.result && p.result.editable);
    const pick = editable.find((p) => p.result.focused) || editable.find((p) => p.frameId === 0) || editable[0];
    if (!pick) return false;
    target = pick.frameId;
  }
  const [res] = await chrome.scripting.executeScript({
    target: { tabId, frameIds: [target] },
    func: insertIntoFocusedField,
    args: [text],
  });
  return res?.result === true;
}
