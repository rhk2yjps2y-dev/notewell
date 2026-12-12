// QuillBird background worker: opens the side panel, and inserts the current note (or one
// section of it) into the text box the user right-clicked or has selected in their EMR.
import { insertIntoTab, splitSections, titleCase } from "./shared.js";

const MENU = "quillbird";

chrome.runtime.onInstalled.addListener(() => {
  chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});
  rebuildMenu();
});
chrome.runtime.onStartup.addListener(rebuildMenu);

chrome.storage.session.onChanged.addListener((changes) => {
  if ("current" in changes) rebuildMenu();
});

async function currentNote() {
  const { current } = await chrome.storage.session.get("current");
  return current && current.note ? current : null;
}

let rebuilding = Promise.resolve();
function rebuildMenu() {
  rebuilding = rebuilding.then(async () => {
    await chrome.contextMenus.removeAll();
    const current = await currentNote();
    chrome.contextMenus.create({ id: MENU, title: "QuillBird", contexts: ["editable"] });
    if (!current) {
      chrome.contextMenus.create({
        id: "none", parentId: MENU, title: "No note yet: open QuillBird to record one",
        contexts: ["editable"], enabled: false,
      });
      return;
    }
    chrome.contextMenus.create({ id: "all", parentId: MENU, title: "Insert whole note", contexts: ["editable"] });
    const sections = splitSections(current.note).filter((s) => s.title && s.text);
    if (sections.length) {
      chrome.contextMenus.create({ id: "sep", parentId: MENU, type: "separator", contexts: ["editable"] });
      sections.forEach((s, i) => chrome.contextMenus.create({
        id: `section:${i}`, parentId: MENU, title: `Insert ${titleCase(s.title)}`, contexts: ["editable"],
      }));
    }
  }).catch((e) => console.warn("QuillBird menu:", e));
  return rebuilding;
}

async function textFor(itemId) {
  const current = await currentNote();
  if (!current) return null;
  if (itemId === "all") return current.note;
  const i = Number(String(itemId).split(":")[1]);
  const section = splitSections(current.note).filter((s) => s.title && s.text)[i];
  return section ? section.text : null;
}

async function flash(tabId, ok) {
  await chrome.action.setBadgeBackgroundColor({ color: ok ? "#13804a" : "#c4301f", tabId });
  await chrome.action.setBadgeText({ text: ok ? "✓" : "!", tabId });
  setTimeout(() => chrome.action.setBadgeText({ text: "", tabId }).catch(() => {}), 2500);
}

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (!tab?.id || info.menuItemId === MENU) return;
  const text = await textFor(info.menuItemId);
  if (!text) return flash(tab.id, false);
  try {
    flash(tab.id, await insertIntoTab(tab.id, text, info.frameId ?? 0));
  } catch (e) {
    console.warn("QuillBird insert:", e);
    flash(tab.id, false);
  }
});

chrome.commands.onCommand.addListener(async (command, tab) => {
  if (command !== "insert-note" || !tab?.id) return;
  const current = await currentNote();
  if (!current) return flash(tab.id, false);
  try {
    flash(tab.id, await insertIntoTab(tab.id, current.note));
  } catch (e) {
    console.warn("QuillBird insert:", e);
    flash(tab.id, false);
  }
});
