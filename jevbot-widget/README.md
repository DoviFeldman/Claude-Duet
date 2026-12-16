# JevBot widget for Android

A home-screen widget plus a tiny app for talking to [JevBot](https://github.com/DoviFeldman/JevBot)
without opening Telegram. The widget has a **keyboard** button and a **mic** button. Either one opens a small
see-through dialog where you type or speak. The message goes to JevBot, and the reply shows in the dialog and
on the widget, which keeps the last reply.

- Kotlin, plain Android framework only: no AndroidX, no Google Play Services. The APK is tiny.
- minSdk 26 (Android 8), targetSdk 34. Built for a Samsung Galaxy S10 on Android 9.

## How it talks to JevBot

JevBot is a Telegram bot. Besides Telegram polling, its chat bridge (`plugins/chat-bridge.mjs`) has a small
HTTP endpoint, which is the one this app uses:

    POST http://127.0.0.1:3999/chat
    {"chat": "widget", "text": "weather tomorrow?"}
    -> {"reply": "...", "ms": 2140, "stats": {...}}      (on failure: HTTP 500 {"error": "..."})

- It listens on **127.0.0.1 only and has no authentication**. To reach it from the phone you put it behind
  something (see below). The app can send a token as `Authorization: Bearer <token>` for that proxy to check.
  JevBot ignores the header.
- `chat` picks the conversation. JevBot keeps one session per chat id:
  - `widget` (the default): a separate conversation just for the widget.
  - `tg:<your Telegram chat id>`: the same conversation as your Telegram chat, so follow-ups carry over.
    Reminders you set from the widget then also arrive in Telegram. With any other chat id, JevBot queues
    reminders in its `GET /outbox`, which this app doesn't read.
- The Telegram Bot API can't be used from the phone instead: a bot never sees messages sent with its own token.
- Slash commands work too (`/new`, `/usage`, ...). The app's **Test connection** button sends `/help`, which the
  bridge answers itself without calling a model, so the test is free.

Nothing in JevBot needs to change.

## Setup

### 1. Make JevBot reachable from the phone (pick one)

**Tailscale (simplest, private).** Install Tailscale on the server and on the phone, then on the server run:

    tailscale serve --bg 3999

Bot URL in the app: `https://<server-name>.<your-tailnet>.ts.net/chat`. Only your own devices can reach it.

**HTTPS reverse proxy with a token (Caddy example).** Keep the token long and secret: anyone who has it can
drive JevBot, including asking it to edit its own code.

    jevbot.example.com {
        @widget {
            path /chat
            header Authorization "Bearer {$JEVBOT_WIDGET_TOKEN}"
        }
        handle @widget {
            reverse_proxy 127.0.0.1:3999
        }
        respond 401
    }

Bot URL: `https://jevbot.example.com/chat`. Token: the value of `JEVBOT_WIDGET_TOKEN`.

A Cloudflare Tunnel with Cloudflare Access works the same way. Plain `http://` URLs are allowed (for LAN or
Tailscale IPs), but use HTTPS whenever the traffic crosses the internet.

### 2. Install the app

1. Download `jevbot-widget.apk` from the repo's **Releases** page (tags `jevbot-widget-v*`, e.g. `jevbot-widget-v0.1`) on the phone.
2. Open it. Samsung asks to allow installs from the browser or My Files: allow it once.
3. Open **JevBot**, enter the Bot URL, the token (if any) and the chat id, then tap **Test connection**.
4. Long-press the home screen, then **Widgets**, then **JevBot**, and drag it onto the screen (4x2 by default; it resizes).

Newer releases install over older ones, because every build is signed with the same key (see Notes).

## Voice input on Samsung

The mic button uses Android's built-in speech recognition (`RecognizerIntent.ACTION_RECOGNIZE_SPEECH`, with
`EXTRA_PREFER_OFFLINE` to ask for on-device recognition). The app records nothing itself. On a Galaxy S10:

- The request goes to whichever voice-input service the phone has. Usually that's the **Google app** ("Google
  voice typing"), which shows its "Speak now" popup. On some firmware it goes to **Samsung's voice input**
  instead. Offline recognition works only if that service has the offline language pack (Google:
  Settings → General management → Language and input → On-screen keyboard / Google voice typing → Offline
  speech recognition). Otherwise the service may send the audio to its own servers. This is the phone's
  service, not this app.
- If nothing handles that request but a recognition service exists, the app listens inside the dialog with
  `SpeechRecognizer`, and asks for the microphone permission the first time.
- If the phone has no speech recognition at all (for example the Google app is disabled and Samsung's
  service isn't offered), you get a short message and the keyboard. Typing always works.
- After speaking, the recognized text is shown and sent right away.

## Building

GitHub Actions does all of this (`.github/workflows/jevbot-widget.yml` at the repo root; it runs only when `jevbot-widget/**` or the workflow changes):

| Job | What it does |
| --- | --- |
| `build` | Validates the Gradle wrapper, runs JVM unit tests (`JevBotClientTest`), builds the debug and release APKs, runs Android lint (report only), uploads `jevbot-widget-apk` and the reports |
| `smoke` | Starts an Android 9 / API 28 emulator (`reactivecircus/android-emulator-runner`, KVM on), runs `ci/smoke.sh`, uploads screenshots, UI dumps and logcat as `smoke-test-results` |
| `release` | On a pushed `jevbot-widget-v*` tag, or **Actions → JevBot widget → Run workflow** with `release_tag` (e.g. `jevbot-widget-v0.1`): a GitHub Release with both APKs |

`ci/smoke.sh` starts `ci/mock_jevbot.py` (a stand-in for JevBot's `/chat` that requires a token). It installs
the debug APK and writes the app's settings through `run-as` (bot URL `http://10.0.2.2:8099/chat`, which is
the host as seen from the emulator). Then:

1. **Widget added:** a debug-only `WidgetHostTestActivity` (an `AppWidgetHost`, what a launcher is) binds a
   real JevBot widget with `AppWidgetManager.bindAppWidgetIdIfAllowed` (after `adb shell appwidget grantbind`).
   Checks: the provider got `APPWIDGET_UPDATE`, `dumpsys appwidget` lists it, its RemoteViews render.
2. **Dialog:** opens the ask dialog with a message and auto-send. Checks: the mock's reply is on screen, the
   mock got exactly `{"chat", "text"}` with the right chat id and Bearer token, the reply is stored.
3. **Widget updated:** the bound widget now shows the question and the reply.
4. **Mic, no recognizer** (the emulator has none): no crash, the dialog falls back to typing.
5. **Mic, with a recognizer:** a debug-only `FakeSpeechActivity` (disabled until the test switches it on through the debug host activity)
   answers `ACTION_RECOGNIZE_SPEECH` like Google/Samsung voice input would. The test taps the widget's mic
   button; the "heard" text must reach the mock and its reply must show in the dialog, then on the widget.
6. **Typed:** types a message with `adb shell input` and presses Enter (warning only, unless `STRICT_TYPED=1`).

Screenshots of every step, UI dumps, `dumpsys appwidget`, the mock's requests and logcat are uploaded as
`smoke-test-results`.

Locally, with Android Studio or the SDK installed (`ANDROID_HOME` set):

    ./gradlew testDebugUnitTest assembleDebug     # APK: app/build/outputs/apk/debug/app-debug.apk
    APK=app/build/outputs/apk/debug/app-debug.apk bash ci/smoke.sh   # with an emulator running

## Layout

    app/src/main/java/com/jevbot/widget/
      JevBotClient.kt          HTTP client for POST /chat (pure JVM, unit-tested)
      Prefs.kt                 settings + last exchange (shared_prefs/jevbot.xml)
      BotSender.kt             background send, saves the reply, refreshes widgets and the open dialog
      JevBotWidgetProvider.kt  the home-screen widget
      AskActivity.kt           the translucent ask dialog (typing, voice)
      SettingsActivity.kt      launcher screen: URL, token, chat id, connection test
    app/src/debug/                      debug build only: exports the dialog for adb, plus the test-only
                                        WidgetHostTestActivity and FakeSpeechActivity (not in the release APK)
    app/src/test/.../JevBotClientTest.kt
    ci/mock_jevbot.py, ci/smoke.sh
    ../.github/workflows/jevbot-widget.yml

## Notes

- **Settings storage:** plain app-private SharedPreferences. Only this app can read them on a non-rooted
  phone, and backup is turned off. EncryptedSharedPreferences would add AndroidX + Tink and is deprecated.
- **Signing:** `app/debug.keystore` is a committed, throwaway debug key (password `android`), so every build
  is signed the same way and updates install cleanly. It is not a secret and is not for Play Store releases.
- **Debug vs release APK:** the debug APK exports the ask dialog so the smoke test can start it with
  `adb shell am start`. That means other apps on the phone could open it with a pre-filled message. Install
  `jevbot-widget.apk`, the release build, where the dialog is private to the app.
- **Long answers:** JevBot can take a while (web search, several tool steps). The app waits up to 3 minutes.
  You can close the dialog: the reply still lands on the widget.
