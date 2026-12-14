# Chrome Web Store listing

Copy these into the [developer dashboard](https://chrome.google.com/webstore/devconsole) when you
create the item. Upload `dist/quillbird-chrome-extension-<version>.zip` (from
`python tools/build_extension.py`, or the **Chrome extension** workflow's artifact).

Images are in [`assets/`](assets); regenerate them with
`node packaging/chrome-web-store/make_assets.mjs`. They use a made-up EMR page and a fictional
patient.

---

## Store listing tab

**Name:** QuillBird

**Summary** (132 characters max):

> Private AI scribe for physical therapy. Record the session and insert the draft note into your EMR, section by section.

**Description:**

> QuillBird is an AI scribe for physical therapy clinics. It sits in Chrome's side panel next to your EMR, so you can document without switching windows.
>
> HOW IT WORKS
> • Open QuillBird beside your EMR and press Start recording (with the patient's consent).
> • When the session ends, QuillBird transcribes it and drafts the note: daily note, initial evaluation, progress report, discharge summary or a home exercise summary for the patient.
> • Each section (Subjective, Objective, Assessment, Plan) has its own Insert button. Click a box in your EMR, press Insert, and the text goes right in. You can also right-click any text box, or press Alt+Shift+N.
> • Every intervention is listed with its minutes. QuillBird never assigns CPT codes or billing units: the therapist does.
>
> PRIVATE BY DESIGN
> • QuillBird runs on your clinic's own computer (Mac, Windows or Chromebook). Audio is transcribed on the device and never stored.
> • The extension talks only to the QuillBird app on your computer. It doesn't read your web pages, and only types into the box you choose, when you ask.
> • Your sign-in and the current note are kept in memory only and cleared when you sign out or close Chrome.
> • No analytics, no ads, no tracking.
>
> REQUIREMENTS
> The QuillBird app must be installed and running on the same computer. The extension is free; the QuillBird app needs a clinic subscription (from $49 per clinician per month). Visit quillbird.github.io to request a demo.
>
> QuillBird drafts documentation and is not a medical device. A licensed clinician must review every note before it enters the medical record.

**Category:** Productivity › Workflow & Planning

**Language:** English (United States)

**Graphic assets:**
- Store icon: `apps/chrome-extension/icons/icon-128.png`
- Screenshots (1280×800): `assets/screenshot-1-note.png`, `assets/screenshot-2-record.png`,
  `assets/screenshot-3-privacy.png`
- Small promo tile (440×280): `assets/promo-tile-440x280.png`

**Official URL / Homepage:** https://quillbird.github.io

**Support URL:** https://quillbird.github.io/download.html (its footer has the support email)

---

## Privacy practices tab

**Single purpose:**

> QuillBird drafts physical therapy notes with the user's own QuillBird app and inserts them into the clinic's EMR.

**Permission justifications:**

| Permission | Justification |
|---|---|
| `sidePanel` | The extension's interface is a side panel shown next to the user's EMR. |
| `storage` | Saves two settings (the QuillBird app's address and the last note type) and keeps the session token and current note in memory-only session storage. |
| `contextMenus` | Adds a "QuillBird" menu to editable text boxes so the user can insert the note, or one section of it, into the box they right-clicked. |
| `activeTab` | When the user picks the right-click menu or the keyboard shortcut, inserts the note into the current page's selected text box. |
| `scripting` | Types the note into the text box the user selected, only when the user presses Insert, uses the menu or uses the shortcut. |
| Host permission `http://127.0.0.1:47321/*`, `http://localhost:47321/*` | The QuillBird app runs on the user's own computer at this address; the extension sends recordings to it and receives notes from it. |
| Optional host permissions (`https://*/*`, `http://*/*`) | Requested one site at a time, only when the user chooses to allow QuillBird to insert notes on their EMR's website, or to connect to a QuillBird server at another address. |

**Remote code:** No, I am not using remote code.

**Data usage:** tick
- **Health information** (session audio, transcripts and notes)
- **Authentication information** (the session token for the user's QuillBird app)

Then tick all three certifications:
- I do not sell or transfer user data to third parties, outside of the approved use cases.
- I do not use or transfer user data for purposes that are unrelated to my item's single purpose.
- I do not use or transfer user data to determine creditworthiness or for lending purposes.

**Privacy policy URL:** https://quillbird.github.io/privacy.html

---

## Distribution tab

- **Visibility:** Unlisted to start (only people with the link can find it). Switch to Public
  later.
- **Regions:** United States (add more when you sell there).
- **Pricing:** free. The Chrome Web Store doesn't handle payments; clinics pay for the QuillBird
  app's subscription directly, and the description says so.

---

## Notes for the reviewer (Test instructions tab)

The extension needs the QuillBird app running on the same computer, so reviewers need a way to
run it. Put a download link for the current desktop app where they can reach it (for example a
release file on the website), then paste:

> The extension is a companion to the QuillBird desktop app, which must run on the same computer.
> 1. Download and install QuillBird for Mac or Windows: <download link>
> 2. Open it. Its window shows a one-time setup code and the browser opens the setup page. Enter the code and create an account.
> 3. Open the extension (toolbar icon or Alt+Shift+Q) and sign in with that account.
> 4. Press Start recording and speak for a few seconds, then press Done. The transcript appears. (Writing the note needs an AI service configured in the app's Settings › AI; without one, the transcript still shows.)
> 5. On any web page with a text box, click the box and press Insert on a section, or right-click the box and choose QuillBird.
