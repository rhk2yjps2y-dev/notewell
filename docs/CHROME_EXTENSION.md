# QuillBird Chrome extension

The extension puts QuillBird in Chrome's side panel, next to the EMR. Therapists record the
session, get the draft note in sections, and insert each section straight into the matching box
in the EMR. It works in Chrome on Chromebooks, Macs and Windows PCs, and in Microsoft Edge.

The extension is a front end only: it talks to the QuillBird app on the same computer
(`http://127.0.0.1:47321`), which does the transcribing and keeps the data. Audio goes from the
microphone straight to the app.

## Using it

1. Open QuillBird (the app) and leave it running.
2. Click the QuillBird icon in Chrome's toolbar (or press **Alt+Shift+Q**). Sign in with your
   QuillBird account.
3. Enter the patient's initials, pick the note type and press **Start recording**. Get the
   patient's consent first. Pause and resume as needed, then press **Done**.
4. The transcript and the draft note appear. **Rewrite note** tries again; **Edit** changes it.
5. To put the note in your EMR:
   - Click the box in the EMR (for example *Subjective*), then press **Insert** on that section;
     or **Insert all** for the whole note.
   - Or right-click the box in the EMR and choose **QuillBird › Insert Subjective** (or any other
     section).
   - Or press **Alt+Shift+N** to insert the whole note into the selected box.
   - **Copy** works everywhere, for pasting by hand.
6. Review the note in the EMR and sign it as usual.

The first time you press **Insert** on your EMR's website, QuillBird asks for permission to type
on that site. Allow it once (or add the EMR under **Settings › Your EMR**). Right-clicking works on
any site without that step.

## Privacy and permissions

| Permission | Why |
|---|---|
| Side panel | Shows QuillBird beside the EMR. |
| Access to `127.0.0.1:47321` and `localhost:47321` | Talks to the QuillBird app on this computer. |
| Context menus, active tab, scripting | Types the note into the box you right-clicked or selected, only when you ask. |
| Storage | Remembers the QuillBird address and your last note type. |
| Microphone (asked when you first record) | Records the session. |
| Your EMR's site (asked when you first insert there) | Lets the **Insert** button type into it. |

- The extension can't read your EMR pages or your browsing. It only runs on a page at the moment
  you insert a note, and only types into the box you chose.
- Your sign-in and the current note are kept **in memory only** (Chrome's session storage). They
  are never written to disk, web pages can't read them, and they are cleared when you sign out or
  close the browser. The QuillBird app signs you out after 15 minutes of inactivity.
- The extension sends data only to the QuillBird app. It has no analytics and loads no code from
  the internet.

## Installing it in a clinic

- **One computer:** install it from the Chrome Web Store listing (once it's published), or from
  the zip below for testing.
- **Managed Chromebooks or Chrome browsers:** in the Google Admin console, *Devices › Chrome ›
  Apps & extensions › Users & browsers*, add the extension by its ID and set it to **Force
  install**, pinned to the toolbar. The same page can allow Linux for the
  [Chromebook app](CHROMEBOOK.md).

Testing an unpublished build: download `quillbird-chrome-extension-<version>.zip` from the
**Chrome extension** workflow's artifacts (or a release), unzip it, open `chrome://extensions`,
turn on **Developer mode**, click **Load unpacked** and choose the unzipped folder.

## Publishing to the Chrome Web Store

1. Register a developer account at the
   [Chrome Web Store developer dashboard](https://chrome.google.com/webstore/devconsole)
   (one-time $5 fee) under the company's Google account.
2. **New item** › upload the zip.
3. Store listing: name, description, screenshots (1280×800; the side panel next to an EMR works
   well), the 128×128 icon (`apps/chrome-extension/icons/icon-128.png`) and a small promo tile
   (440×280).
4. **Privacy practices:**
   - Single purpose: "Drafts physical therapy notes with the user's own QuillBird app and inserts
     them into the EMR."
   - Justify each permission with the table above.
   - Data usage: tick **Health information** and **Authentication information**; state that data
     is sent only to the user's own QuillBird app, is not sold, and is not used for anything
     unrelated to the extension's purpose.
   - Privacy policy URL: required. Publish the practice-facing privacy policy on the website.
5. **Distribution:** **Unlisted** (only people with the link) is a good start for selling to
   clinics directly; **Private** limits it to a Google Workspace domain. Public listing can come
   later.
6. Submit for review (usually a few days). Copy the extension's ID for the Google Admin setup
   above.

Releases: the version in `apps/chrome-extension/manifest.json` must match QuillBird's version
(CI checks). Tagging a release attaches the zip; upload it to the dashboard as a new version.

## Development

```sh
pip install -e .
cd apps/chrome-extension/test && npm install && npx playwright install chromium
node e2e.mjs screenshots      # end-to-end test in Chromium, with screenshots
python tools/build_extension.py   # dist/quillbird-chrome-extension-<version>.zip
```

To try it by hand, run QuillBird (`quillbird-desktop`), then load `apps/chrome-extension` with
**Load unpacked**.
