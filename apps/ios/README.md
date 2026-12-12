# QuillBird for iPhone and iPad

A native SwiftUI app (iOS 17+) with two modes, chosen on first launch:

- **Server:** sign in to your QuillBird server. Transcription and note writing happen there;
  nothing about visits is stored on the device.
- **On this device:** Apple's on-device speech recognition and Apple Intelligence (iOS 26+ on a
  capable device). No server, no internet. Visits are encrypted by iOS Data Protection, excluded
  from backups and deleted automatically after a set number of days.

```sh
brew install xcodegen
xcodegen generate        # creates QuillBird.xcodeproj from project.yml
open QuillBird.xcodeproj
```

| Folder | What's in it |
|---|---|
| `QuillBird/App` | App entry, `AppModel` (mode, sign-in, visit list, lock), theme |
| `QuillBird/Backends` | `VisitBackend` protocol, `ServerBackend` (REST API), `OnDeviceBackend` + `LocalStore` |
| `QuillBird/Services` | Recorder, on-device transcriber (Speech), note writer (FoundationModels), Face ID lock |
| `QuillBird/Views` | SwiftUI screens |
| `QuillBird/Models` | Visit types and the note templates (kept in sync with `src/quillbird/templates.py`) |

Publishing to the App Store: see [docs/APP_STORE.md](../../docs/APP_STORE.md).
