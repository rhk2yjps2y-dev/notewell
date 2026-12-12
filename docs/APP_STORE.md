# Putting QuillBird on phones and the App Store

There are three ways to get QuillBird onto an iPhone or iPad. They build on each other.

| | How | Cost | Apple review |
|---|---|---|---|
| 1. Home Screen web app | Open your server in Safari › Share › Add to Home Screen | Free | None |
| 2. Native app, server mode | The iOS app in `apps/ios`, signed in to your QuillBird server | $99/yr developer program | Yes |
| 3. Native app, on-device mode | The same app with no server: Apple speech recognition + Apple Intelligence | $99/yr developer program | Yes |

Options 2 and 3 are one app. The user picks the mode on first launch and can switch in Settings.

## 1. Home Screen web app (works today)

1. Run a QuillBird server with HTTPS (see `deploy/` and the README).
2. On the iPhone, open the server's address in **Safari**.
3. Tap **Share** › **Add to Home Screen** › **Add**.

It opens full screen with the QuillBird icon. Nothing is cached offline on purpose, so no patient
information stays on the phone. On Android, Chrome offers **Install app**.

## 2 and 3. The native app

### What the app does

- **Server mode:** sign in with a QuillBird account (2FA supported). Audio is uploaded to *your*
  server for transcription and note writing, then deleted. Nothing about visits is stored on the
  device; the session lives in memory and you sign in again each launch.
- **On-device mode:** speech is transcribed by Apple's recognizer with `requiresOnDeviceRecognition`
  (audio never leaves the device). Notes are written by Apple Intelligence's on-device model
  (iOS 26+, iPhone 15 Pro or later, M-series iPad). Visits are saved with
  `NSFileProtectionComplete` (encrypted, unreadable while locked), excluded from backups, and
  deleted after 7/30/90 days.
- Both modes: Face ID / passcode lock, a privacy cover in the app switcher, copy to this device
  only with a two-minute expiry, and an accent color picker.

### Build it

You need a Mac with Xcode 26 or later.

```sh
brew install xcodegen
cd apps/ios
xcodegen generate
open QuillBird.xcodeproj
```

Pick a simulator or your iPhone and press Run. To run on your own phone, choose your team under
**Signing & Capabilities** (a free Apple ID works for testing on your own device).

No Mac? The **iOS** GitHub Actions workflow builds the app on every change to `apps/ios`, and can
upload to TestFlight for you (below).

### Before you submit: decisions only you can make

1. **Who publishes it.** Apple's App Review Guideline 5.1.1(ix) says apps in highly regulated
   fields such as **healthcare** should be submitted by a *legal entity* that provides the service
   (a company, clinic or nonprofit), not an individual. Enroll in the Apple Developer Program as an
   **organization**. That needs a D-U-N-S number (free from Dun & Bradstreet, takes a few days) and
   costs **$99 per year**. An individual account will very likely be rejected for this app.
2. **Bundle ID.** Change `PRODUCT_BUNDLE_IDENTIFIER` in `apps/ios/project.yml` (or the
   `IOS_BUNDLE_ID` variable for CI) to one under a domain you control, e.g. `com.yourclinic.quillbird`.
3. **Team ID.** Set `DEVELOPMENT_TEAM` in `project.yml`, or the `APPLE_TEAM_ID` secret for CI.
4. **HIPAA.** If you run a server for other practices you are their business associate: you need
   BAAs, a risk assessment and the controls in [HIPAA.md](HIPAA.md). On-device mode keeps PHI on the
   clinician's own device, which is simpler, but the practice still owns its compliance.

### Upload with GitHub Actions (no Mac needed)

1. In [App Store Connect](https://appstoreconnect.apple.com) › Users and Access › Integrations,
   create an **App Store Connect API key** with the *App Manager* role. Download the `.p8` file
   (you can only download it once).
2. In [Certificates, Identifiers & Profiles](https://developer.apple.com/account/resources/identifiers/list),
   register your bundle ID. Then in App Store Connect create the app (My Apps › **+** › New App).
3. In the GitHub repo › Settings › Environments, create an environment called `app-store`
   (add yourself as a required reviewer if you like) and add:
   - secrets: `APPLE_TEAM_ID`, `ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_KEY_P8` (paste the whole `.p8` file)
   - variable: `IOS_BUNDLE_ID`
4. Actions › **iOS** › Run workflow › tick **Also archive and upload to TestFlight**.

The build appears in TestFlight after Apple processes it (usually 10-30 minutes). Install the
TestFlight app on your phone to try it, then submit that build for review.

### App Store Connect listing

- **Category:** Medical (primary), Productivity (secondary).
- **Age rating:** answer "Medical/Treatment Information: Infrequent/Mild" if asked; no other content.
- **Price:** free.
- **Privacy policy URL:** required. Host one (e.g. a page on your site) that says what is
  collected: in on-device mode nothing leaves the device; in server mode data goes only to the
  server the clinician signs in to, which the clinic operates.
- **Screenshots:** 6.9" iPhone and 13" iPad. Use sample (fake) patients only.

### App Privacy ("nutrition label")

If you, the publisher, never receive any data (on-device mode, and server mode pointed at the
clinic's own server), answer **Data Not Collected**. Apple's definition only counts data sent off
the device to you or your partners. If *you* host the server for customers, declare
**Health & Fitness › Health**, **Audio Data**, and **Other User Content**, all *linked to the
user*, used for *App Functionality*, and *not* used for tracking.

The app ships a privacy manifest (`PrivacyInfo.xcprivacy`) declaring no tracking and the required
reasons for the UserDefaults and file timestamp APIs.

### Notes for the App Review team

Paste something like this into **App Review Information › Notes**, and give them a working demo
account on a test server filled with fake data:

> QuillBird helps clinicians draft visit notes. A licensed clinician records a visit with the
> patient's consent, the app transcribes it and drafts a note, and the clinician reviews and edits
> it before using it. It is a documentation tool, not a medical device: it does not diagnose,
> recommend treatment or give medical advice, and every note is labeled as a draft for clinician
> review.
>
> To review server mode: choose "Connect to a QuillBird server", enter `https://demo.example.org`,
> username `appreview`, password `…`. The server contains only fictional patients.
> To review on-device mode: choose "Use on this device only" (note writing needs Apple Intelligence).
>
> We are a [clinic / company], the legal entity that provides this service.

Expect questions about the medical use; answer that it is clinical documentation software that
does not diagnose or treat. Common rejection reasons to avoid: no demo account, a demo server that
is down, screenshots with real patient data, a missing privacy policy, or submitting from an
individual account.

### Export compliance

The app only uses encryption provided by iOS (HTTPS and Data Protection), so `Info.plist` sets
`ITSAppUsesNonExemptEncryption` to `false` and App Store Connect won't ask about it each upload.
