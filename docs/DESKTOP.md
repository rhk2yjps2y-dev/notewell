# QuillBird desktop app

QuillBird for clinic laptops: a normal Mac or Windows app, or a Linux app on Chromebooks (see
[CHROMEBOOK.md](CHROMEBOOK.md)). Everything runs on the laptop. The
[Chrome extension](CHROME_EXTENSION.md) adds a side panel next to the EMR.

## How it works

- Opening **QuillBird** starts a private server that only this computer can reach
  (`127.0.0.1:47321`) and opens it in the default browser. A small window shows that it's running,
  with **Open QuillBird** and **Quit** buttons. Closing the window stops QuillBird.
- **Transcription** runs on the laptop with a bundled Whisper model (no internet needed). Audio is
  decoded in memory and never written to disk.
- **Notes** are written by Claude (best quality; needs internet and a BAA with Anthropic) or by a
  local model through [Ollama](https://ollama.com) (fully offline). An administrator chooses in
  **Settings › AI**.
- **Data** lives in the user's app-data folder, encrypted with AES-256:
  - macOS: `~/Library/Application Support/QuillBird`
  - Windows: `%LOCALAPPDATA%\QuillBird`
  - Chromebook / Linux: `~/.local/share/quillbird`
- The **encryption key** is kept in the macOS Keychain or Windows Credential Manager, not next to
  the data, so copying the data folder alone doesn't expose anything.
- Visits are deleted automatically after 30 days. Every sign-in and every time a visit is opened,
  changed or deleted is recorded in the tamper-evident audit log.

## Setting up a clinic laptop

1. Install:
   - **Mac:** open `QuillBird-<version>-macOS.dmg` and drag QuillBird to Applications.
   - **Windows:** run `QuillBird-<version>-Windows-Setup.exe` (no administrator rights needed).
2. Open QuillBird. The window shows a one-time **setup code**; the browser opens the setup page.
   Enter the code and create the administrator account.
3. In **Settings › AI**, choose how notes are written:
   - **Claude:** paste an Anthropic API key from console.anthropic.com, then **Test connection**.
     The practice must have a Business Associate Agreement with Anthropic before using real
     patient data.
   - **Offline (Ollama):** install Ollama, run `ollama pull llama3.1` (or another model), choose
     **Offline**, then **Test connection**.
4. In **Settings › Users**, add an account for each clinician who uses this laptop.
5. Recommended: turn on two-factor sign-in, use a device passcode, and turn on FileVault (Mac) or
   BitLocker (Windows) full-disk encryption.

Tip: in Chrome or Edge, use **Install QuillBird** (the icon in the address bar) to give it its own
window and Dock/taskbar icon.

### If the laptop is lost or replaced

Visits stay on the laptop and are unreadable without the user's login and the key in the
keychain. There is no cloud copy, by design: QuillBird keeps drafts for 30 days, and the EHR is the
record. Don't back the data folder up to cloud storage.

## Publishing downloads

Customers and Chrome Web Store reviewers download the apps from
https://quillbird.github.io/download.html. It links to the latest release of the website repo
(Quillbird/quillbird.github.io), which the **Desktop app** workflow fills in: on a version tag, or
when run from the Actions tab with **Publish the installers** ticked.

One-time setup (needs a GitHub token, because the website is a different repo):

1. On GitHub: your profile picture › **Settings › Developer settings › Personal access tokens ›
   Fine-grained tokens › Generate new token**.
2. Name it `QuillBird website releases`. Resource owner: **Quillbird**. Repository access: **Only
   select repositories** › `Quillbird/quillbird.github.io`. Permissions › Repository permissions ›
   **Contents: Read and write**. Pick an expiration (you'll need to renew it then).
3. Copy the token. In this repo: **Settings › Secrets and variables › Actions › New repository
   secret**, name `WEBSITE_RELEASE_TOKEN`, paste the token, **Add secret**.

## Building it

Builds run in GitHub Actions (**Desktop app** workflow): on a version tag, or from the Actions tab
with **Run workflow**. Each run tests the packaged app (it starts and transcribes a sample visit
offline) and produces a `.dmg`, a Windows installer and Linux `.deb` packages (x64 and ARM, for
Chromebooks; each is also installed and started on Debian 12) as downloadable artifacts. On a tag they
are attached to the GitHub release.

Locally:

```sh
pip install '.[local,desktop]' pyinstaller
python packaging/fetch_model.py                     # bundle the Whisper model (~140 MB)
python tools/third_party_notices.py --extra local --extra desktop \
  --out packaging/build/THIRD_PARTY_NOTICES.md --full packaging/build/THIRD_PARTY_LICENSES.txt
pyinstaller packaging/quillbird.spec --noconfirm    # dist/QuillBird.app or dist/QuillBird/
python packaging/test/e2e.py dist/QuillBird/QuillBird   # end-to-end check
```

Run from source without packaging: `quillbird-desktop` (add `--headless` for no window).

## Before selling: code signing

Unsigned apps trigger security warnings, which customers won't (and shouldn't) click through:

| | Without signing | To fix |
|---|---|---|
| macOS | "QuillBird can't be opened" (Gatekeeper). Workaround: System Settings › Privacy & Security › **Open Anyway** | Apple Developer Program ($99/yr, organization account): sign with a **Developer ID Application** certificate and **notarize** with `notarytool` |
| Windows | SmartScreen "Windows protected your PC". Workaround: **More info › Run anyway** | A code-signing certificate (e.g. Azure Trusted Signing, about $10/month, or an OV/EV certificate) and `signtool` |

Both can be added to the workflow with the certificates stored as GitHub secrets. The macOS build
is for Apple silicon (M1 and newer); add an Intel build only if a customer needs it.

## Licensing

Customers use QuillBird under the [EULA](../legal/EULA.md) (draft: have a lawyer finalise it).
Each build ships `LICENSE`, `THIRD_PARTY_NOTICES.md` and `THIRD_PARTY_LICENSES.txt` for the
bundled open-source components. License keys and seat limits are not enforced in the app yet.
