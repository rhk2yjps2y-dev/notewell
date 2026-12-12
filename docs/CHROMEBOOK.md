# QuillBird on a Chromebook

QuillBird runs on the Chromebook itself, like on a Mac or Windows laptop: transcription happens on
the device and patient data stays there. ChromeOS runs it through its built-in Linux environment,
and the [Chrome extension](CHROME_EXTENSION.md) puts QuillBird beside your EMR in a side panel.

## What you need

- A Chromebook that can run Linux apps (most models from 2019 on). Intel, AMD or ARM.
- 8 GB of memory and a recent Intel Core i3 / AMD Ryzen 3 or better are recommended. Slower
  Chromebooks work, but transcribing a long session takes longer.
- About 2 GB of free space for the Linux environment and QuillBird.
- **Managed (work) Chromebooks:** the clinic's Google Admin must allow Linux. In the Admin console
  go to *Devices › Chrome › Settings › Users & browsers* and set **Linux virtual machines** to
  allowed (and the same under *Device settings* if it's set there).

## Install

1. **Turn on Linux:** Settings › About ChromeOS › Developers › Linux development environment ›
   **Set up**. Accept the defaults. This takes a few minutes, once.
2. **Download** the QuillBird `.deb` for the Chromebook's processor:
   - Most Chromebooks (Intel or AMD): `quillbird_<version>_amd64.deb`
   - ARM Chromebooks (MediaTek, Qualcomm): `quillbird_<version>_arm64.deb`

   Not sure? Settings › About ChromeOS › Additional details shows the platform; or install the
   amd64 one and ChromeOS will say if it doesn't fit.
3. Open the **Files** app, double-click the `.deb` and choose **Install**.
4. Open **QuillBird** from the launcher (it's in the **Linux apps** folder). Pin it to the shelf
   if you like.
5. The first time, QuillBird's window shows a one-time **setup code** and the browser opens the
   setup page. Enter the code and create the administrator account, then follow
   [Setting up a clinic laptop](DESKTOP.md#setting-up-a-clinic-laptop) from step 3.
6. Install the [QuillBird Chrome extension](CHROME_EXTENSION.md) and sign in.

QuillBird opens at `http://localhost:47321`. If that page doesn't load, add the port once:
Settings › About ChromeOS › Developers › Linux development environment › **Port forwarding** ›
Add, port `47321`, TCP. (Recent ChromeOS versions forward it automatically.)

## Day to day

Open QuillBird from the shelf at the start of the day, and leave its window open. Use the
extension's side panel next to your EMR, or the full app in its own browser tab.

## Data and security on a Chromebook

- Data lives inside the Linux environment, in `~/.local/share/quillbird`, encrypted with AES-256.
  The encryption key is kept in a file there, readable only by the Linux user.
- ChromeOS encrypts each user's data, including the Linux environment, with their Google account
  sign-in. Use a strong Chromebook password or PIN and lock the screen when you step away.
- Removing Linux (Settings › Developers › Linux › Remove) deletes QuillBird and all its data.
- Don't back the Linux environment up to Google Drive: QuillBird keeps drafts for 30 days, and
  the EMR is the record.

## Updating and removing

- **Update:** install the newer `.deb` the same way. Data is kept.
- **Remove:** right-click QuillBird in the launcher › **Uninstall**. Data stays in
  `~/.local/share/quillbird` until you delete it or remove Linux.
