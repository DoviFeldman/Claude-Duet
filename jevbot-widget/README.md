# JevBot widget for Android

A home-screen widget plus a tiny settings app for talking to [JevBot](https://github.com/DoviFeldman/JevBot)
without opening Telegram. Everything happens on the widget, with no popups:

- **Mic button:** the widget shows "Listening…" and the words as you say them, then "Thinking…", then JevBot's
  reply. No screen opens. (A short "JevBot is listening" notification shows while the mic is on.)
- **Keyboard button:** a thin, see-through text bar appears just above the keyboard. There's no dimming and no
  dialog frame, so the widget stays visible behind it. Press Send (or Enter) and the bar closes. The reply shows
  on the widget. (A widget can't hold a text field itself on any Android version, so this is the smallest option.)
- The widget always shows your last question and JevBot's last reply. Tapping the reply opens the text bar too.
- Looks: one rounded card with a status pill ("Listening…", "Thinking…", or a voice problem) and the reply
  (up to 4 lines). It follows the phone's light/dark mode. Resize it: at about 2x1 it switches to a compact
  layout (one line and the two buttons). The default size is 4x2.

- Kotlin, plain Android framework only: no AndroidX, no Google Play Services. The APK is tiny.
- minSdk 26 (Android 8), targetSdk 34. Built for a Samsung Galaxy S10 on Android 9.

## How it talks to JevBot

JevBot is a Telegram bot. Besides Telegram polling, its chat bridge (`plugins/chat-bridge.mjs`) has a small
HTTP endpoint, which is the one this app uses:

    POST http://127.0.0.1:3999/chat
    {"chat": "widget", "text": "weather tomorrow?"}
    -> {"reply": "...", "ms": 2140, "stats": {...}}      (on failure: HTTP 500 {"error": "..."})

- It listens on **127.0.0.1 only and has no authentication**. To reach it from the phone you put a tunnel in
  front of it (see below). The app can send credentials for that tunnel; JevBot ignores them:
  - a Cloudflare Access service token as `CF-Access-Client-Id` / `CF-Access-Client-Secret` headers;
  - a token as `Authorization: Bearer <token>` (for a proxy that checks one).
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

### 1. Make JevBot reachable from the phone: Cloudflare Tunnel

`cloudflared` runs on the JevBot server and connects out to Cloudflare. Nothing has to be opened on the
server, and JevBot keeps listening on 127.0.0.1 only. You need a domain on Cloudflare (`example.com` below).

1. Install `cloudflared` on the server
   ([downloads](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)),
   then log in and create the tunnel and its hostname:

       cloudflared tunnel login                                  # opens a browser; pick your domain
       cloudflared tunnel create jevbot                          # prints the tunnel UUID, writes ~/.cloudflared/<UUID>.json
       cloudflared tunnel route dns jevbot jevbot.example.com    # DNS record pointing at the tunnel
       cloudflared tunnel run --url http://localhost:3999 jevbot # try it (Ctrl+C to stop)

2. Run it as a service, so it survives reboots. Create `~/.cloudflared/config.yml`:

       tunnel: <UUID>
       credentials-file: /home/<you>/.cloudflared/<UUID>.json
       ingress:
         - hostname: jevbot.example.com
           service: http://localhost:3999
         - service: http_status:404

   Then run `sudo cloudflared service install`. It copies the config to `/etc/cloudflared/` and starts the
   service. Check it with `systemctl status cloudflared`.

3. **Lock it with Cloudflare Access (do this).** Without it, anyone who finds the URL can drive JevBot,
   including asking it to edit its own code. In the Cloudflare Zero Trust dashboard:
   - **Access → Service Auth → Service Tokens → Create Service Token** (e.g. "jevbot-widget"). Copy the
     **Client ID** and **Client Secret**. The secret is shown only once.
   - **Access → Applications → Add an application → Self-hosted**, domain `jevbot.example.com`. Add a policy
     with action **Service Auth** and include **Service Token → jevbot-widget**.

   Requests without the token now get Cloudflare's login page. The app reports that as "Cloudflare Access wants
   a login: check the Access Client ID and Secret".

In the app: **Bot URL** `https://jevbot.example.com/chat`, **Cloudflare Access Client ID** and **Client
Secret** from the service token. Leave **Token** empty.

**Quick test without a domain:** `cloudflared tunnel --url http://localhost:3999` prints a random
`https://<words>.trycloudflare.com` address. It changes every time cloudflared restarts, and Access can't
protect it, so anyone who has the URL can use JevBot. Use it only for a quick try.

**Other options.** Any tunnel or HTTPS proxy that forwards `/chat` to `127.0.0.1:3999` works. For example
Tailscale (`tailscale serve --bg 3999`, URL `https://<server>.<tailnet>.ts.net/chat`), or Caddy checking
`Authorization: Bearer <token>` (put that token in the app's **Token** field). Plain `http://` URLs are allowed
for a LAN, but use HTTPS whenever the traffic crosses the internet.

### 2. Install the app

1. Download `jevbot-widget.apk` from the repo's **Releases** page (tags `jevbot-widget-v*`, e.g. `jevbot-widget-v0.1`) on the phone.
2. Open it. Samsung asks to allow installs from the browser or My Files: allow it once.
3. Open **JevBot**. Enter the Bot URL, the Cloudflare Access Client ID and Secret (or a token, if your proxy
   uses one) and the chat id, then tap **Test connection**. Tap **Allow microphone** for the widget's mic button.
4. Long-press the home screen, then **Widgets**, then **JevBot**, and drag it onto the screen (4x2 by default; it resizes).

Newer releases install over older ones, because every build is signed with the same key (see Notes).

## Voice input on Samsung

The mic button starts `VoiceService`, a foreground service that runs only while listening. Android 9 gives an
app silence from the mic unless it is on screen or running one. The service uses Android's `SpeechRecognizer`
with the phone's speech service and asks for on-device recognition (`EXTRA_PREFER_OFFLINE`). The app itself
records nothing and sends JevBot only the recognized text. (JevBot's own Groq transcription is for Telegram
voice notes. Its `voice_file` option takes a file path on the server, so the phone can't use it.)

- On a Galaxy S10 the speech service is the **Google app** ("Google voice typing") or **Samsung's voice
  input**. The app uses the one chosen in the phone's settings, else Google's, else any it finds. Offline
  recognition works only if that service has the offline language pack. Otherwise it may send the audio to its
  own servers. That's the phone's service, not this app.
- The mic permission is asked for in the app (**Allow microphone**). Without it the widget says
  "Microphone not allowed…".
- No speech service at all: the widget says so. The keyboard always works.
- Tap the mic again while it's listening to stop early. Silence for a while: "Didn't catch that".

## Building

GitHub Actions does all of this (`.github/workflows/jevbot-widget.yml` at the repo root; it runs only when `jevbot-widget/**` or the workflow changes):

| Job | What it does |
| --- | --- |
| `build` | Validates the Gradle wrapper, runs JVM unit tests (`JevBotClientTest`), builds the debug and release APKs, runs Android lint (report only), uploads `jevbot-widget-apk` and the reports |
| `smoke` | Starts an Android 9 / API 28 emulator (`reactivecircus/android-emulator-runner`, KVM on), runs `ci/smoke.sh`, uploads screenshots, UI dumps and logcat as `smoke-test-results` |
| `release` | On a pushed `jevbot-widget-v*` tag, or **Actions → JevBot widget → Run workflow** with `release_tag` (e.g. `jevbot-widget-v0.1`): a GitHub Release with both APKs |

`ci/smoke.sh` starts `ci/mock_jevbot.py`, a stand-in for JevBot's `/chat`. Like a Cloudflare Tunnel with
Access, it answers 302-to-login without the right `CF-Access-Client-Id`/`-Secret` headers, and it also wants a
Bearer token. The script installs the debug APK and writes the app's settings through `run-as` (bot URL
`http://10.0.2.2:8099/chat`, the host as seen from the emulator). Then:

1. **Widget added:** a debug-only `WidgetHostTestActivity` (an `AppWidgetHost`, which is what a launcher is)
   binds a real JevBot widget with `AppWidgetManager.bindAppWidgetIdIfAllowed`, after
   `adb shell appwidget grantbind`. Checks: `APPWIDGET_UPDATE` handled, listed in `dumpsys appwidget`,
   RemoteViews rendered.
2. **Keyboard:** taps the widget's keyboard button. The input bar must be in front; it types and presses Enter.
   The bar must close, and the widget shows "Thinking…" and then the reply. The mock must get exactly
   `{"chat", "text"}` with the chat id, Bearer token and both Cloudflare headers.
3. **Mic, no speech service** (the emulator has none): a note on the widget. `dumpsys activity` must show the
   widget host still in front, so no dialog opened.
4. **Mic, no permission:** the same, with "Microphone not allowed".
5. **Mic, with permission and a speech service:** a debug-only `FakeRecognitionService` (disabled until the
   test switches it on) answers like Google/Samsung would. Checks: `VoiceService` runs as a foreground service,
   the widget shows "Listening…", the heard text reaches the mock, and the reply shows on the widget. The widget
   host stays in front the whole time, and the service stops afterwards.
6. **Settings:** the Cloudflare fields are shown, and **Test connection** (`/help`) gets through the mock.
7. **Looks:** the compact 2x1 layout is used at 2x1; then dark mode (`cmd uimode night yes`) screenshots of
   the full and compact widget, the input bar and settings.

Screenshots of every step, UI dumps, `dumpsys` output, the mock's requests and logcat are uploaded as
`smoke-test-results`. They are also printed base64 in the job log.

Locally, with Android Studio or the SDK installed (`ANDROID_HOME` set):

    ./gradlew testDebugUnitTest assembleDebug     # APK: app/build/outputs/apk/debug/app-debug.apk
    APK=app/build/outputs/apk/debug/app-debug.apk bash ci/smoke.sh   # with an emulator running

## Layout

    app/src/main/java/com/jevbot/widget/
      JevBotClient.kt          HTTP client for POST /chat (pure JVM, unit-tested)
      Prefs.kt                 settings + last exchange (shared_prefs/jevbot.xml)
      BotSender.kt             background send, saves the reply, refreshes the widgets
      JevBotWidgetProvider.kt  the home-screen widget (status, last question, last reply, mic, keyboard)
      VoiceService.kt          mic button: foreground service + SpeechRecognizer -> JevBot
      QuickInputActivity.kt    keyboard button: thin transparent input bar, closes on send
      SettingsActivity.kt      launcher screen: URL, token, Cloudflare Access id/secret, chat id, test, mic permission
    app/src/debug/                      debug build only: the test-only
                                        WidgetHostTestActivity and FakeRecognitionService (not in the release APK)
    app/src/test/.../JevBotClientTest.kt
    ci/mock_jevbot.py, ci/smoke.sh
    ../.github/workflows/jevbot-widget.yml

## Notes

- **Settings storage:** plain app-private SharedPreferences. Only this app can read them on a non-rooted
  phone, and backup is turned off. EncryptedSharedPreferences would add AndroidX + Tink and is deprecated.
- **Signing:** `app/debug.keystore` is a committed, throwaway debug key (password `android`), so every build
  is signed the same way and updates install cleanly. It is not a secret and is not for Play Store releases.
- **Debug vs release APK:** the debug APK contains the test-only widget host and fake speech service and is
  debuggable. Install `jevbot-widget.apk`, the release build.
- **Long answers:** JevBot can take a while (web search, several tool steps). The app waits up to 3 minutes,
  with "Thinking…" on the widget. The widget shows up to 12 lines; make it taller to see more.
