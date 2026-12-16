# AgentView: an Android app for your own T3 Code server

AgentView is a small Android app (a full-screen WebView) that opens the web UI of a
[T3 Code](https://github.com/pingdotgg/t3code) server you run yourself, for example on a VPS.
It is built for older phones such as a **Samsung Galaxy S10 on Android 9 (API 28)**.
It needs Android 8.0 (API 26) or newer.

> **Unofficial.** AgentView is not affiliated with, endorsed by, or maintained by T3 Tools, Inc.
> "T3 Code" is their trademark, so this app uses its own name and icon.

## Try the official app first

T3 Code has an official Android app on
[Google Play](https://play.google.com/store/apps/details?id=com.t3tools.t3code). Its docs list
Android 7.0+ for notifications, so it may install on Android 9. If Play Store lets you install it,
it does more than this wrapper (T3 Connect, notifications, native composer). Use AgentView if the
official app won't install or run on your phone, or if you just want the plain web UI.

## How it works

```
Phone (AgentView WebView) --Tailscale--> VPS: `t3 serve` on port 3773 (web UI + WebSocket)
```

`t3 serve` hosts the same web UI you get in a desktop browser, with the API and WebSocket on the
same origin. AgentView loads that URL. You sign the app in once with a **pairing URL** (`t3 pair`).
The server then sets a session cookie, and the app keeps it.

---

## 1. Run T3 Code on the VPS

```bash
# as a normal user, never root
curl -fsSL https://t3.codes/install.sh | sh     # installs `t3` to ~/.local/bin
# install and log in to at least one agent CLI (e.g. `claude`, `codex`) on the VPS
```

## 2. Expose it privately with Tailscale (recommended)

Don't open port 3773 to the public internet. The pairing token is effectively a password, and
plain HTTP can be sniffed. Use a private tailnet instead:

1. Install Tailscale on the VPS: `curl -fsSL https://tailscale.com/install.sh | sh && sudo tailscale up`
2. Install the **Tailscale** app on the phone from the Play Store and log in to the same account.
3. In the Tailscale admin console, turn on **MagicDNS** and **HTTPS certificates**. On Linux,
   allow your user to drive Tailscale: `sudo tailscale set --operator=$USER`.
4. Pick **one** of these:

   **A. HTTPS via Tailscale Serve (best):**
   ```bash
   t3 serve --tailscale-serve          # serves https://<vps-name>.<tailnet>.ts.net
   t3 pair --tailscale                 # in another shell: prints an https pairing URL + QR
   ```

   **B. Plain HTTP on the tailnet IP (simpler, still private, but unencrypted inside the tailnet):**
   ```bash
   t3 serve --host "$(tailscale ip -4)" --port 3773
   t3 pair                             # prints http://100.x.y.z:3773/pair#token=...
   ```

5. Keep it running after you log out: `t3 service install` (background service, see
   `t3 --help`), or run it in `tmux`/`systemd`.
6. Optional firewall: `sudo ufw deny 3773` and `sudo ufw allow in on tailscale0`.

T3 Connect (`t3 up`) is T3's own relay. It works with the official app and `app.t3.codes`, not
with this wrapper, because AgentView only talks to one server address directly.

## 3. Prepare the phone (Android 9)

The T3 Code web bundle targets **Chrome/WebView 111+** (from `apps/web/vite.config.ts`).
Android 9's built-in WebView is far older, so you need to update it:

1. Open the Play Store and update **Android System WebView** and **Google Chrome**. On Android 7–9,
   Chrome can be the WebView provider. You can check which one is in use under
   *Settings → Developer options → WebView implementation*.
2. AgentView shows the WebView version on its setup screen. It also warns you on launch if the
   WebView is older than 111.
3. Heads-up: Google stopped shipping new Chrome/WebView versions for Android 8–9 (the last
   version for Android 9 is around 138). That's still well above 111. If a future T3 Code release
   needs a newer engine, the S10's official **Android 12 update** (*Settings → Software update*)
   lifts that limit.

## 4. Install AgentView

1. Download `agentview-debug.apk` from this repo's **Releases** page, or from the
   `agentview-debug-apk` artifact of the latest **Android** workflow run.
2. Open it on the phone. Android 9 asks you to allow **Install unknown apps** for your browser or
   file manager. Allow it, then install.
3. Launch **AgentView** and paste the **pairing URL** from `t3 pair`, e.g.
   `https://vps.tailnet.ts.net/pair#token=ABCD...` or `http://100.x.y.z:3773/pair#token=ABCD...`.
   Then tap **Connect**. The token is used once. Only the server address is stored.
   - To copy the URL to the phone, scan the QR code that `t3 pair` prints with the phone camera,
     then copy the link instead of opening it. Or send it to yourself through a private channel.

### Using the app

| Action | How |
| --- | --- |
| Reload | Pull down at the top of a list (can be turned off on the setup screen), or press Back at the root → **Reload** |
| Back | Android Back goes back in the web app's history. At the root it opens a menu: Reload / Change server / Exit |
| Change server / re-pair | Long-press the app icon → **Change server**, or Back at the root → **Change server** |
| Attach files | Use T3 Code's attach button. Android's file picker opens (multiple files supported) |
| Voice input | The app asks for the microphone permission the first time the page requests it |
| Keyboard | The page resizes above the keyboard (`adjustResize`), so the composer stays visible |

Links to other sites open in your normal browser. Your server's own pages stay in the app.

---

## Build it yourself

You need JDK 17 and the Android SDK (Android Studio or command-line tools) with platform 34.

```bash
./gradlew assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

## CI (`.github/workflows/t3code-android.yml`, jobs *Build WebView fallback* / *WebView fallback on API 28 emulator*)

- **build**: runs `./gradlew assembleDebug` on `ubuntu-latest` (the Android SDK is already on
  the runner) and uploads the APK as an artifact.
- **smoke-test**: turns on KVM and starts a real T3 Code server on the runner
  (`npx t3@latest serve --host 127.0.0.1 --port 3773`; no API key needed just to serve the UI).
  It then boots an **API 28** emulator with `reactivecircus/android-emulator-runner`, installs
  the APK, and types the pairing URL into the setup screen. The URL uses `10.0.2.2`, which is the
  emulator's address for the runner. The test passes when the WebView loads the T3 Code page.
  Screenshots and logcat are uploaded as `smoke-test-results`.
  - Stock API 28 emulator images ship an old WebView with no Play Store, so the React app itself
    usually can't boot there. The job summary reports this. On a real phone with an updated
    WebView it boots normally.
- **release**: on pushes to `main` (pre-release `build-N`) or `v*` tags (normal release), it
  attaches the APK to a GitHub Release.

### Stable signing key (so updates install over the old version)

Each runner signs debug builds with a random key, so Android will refuse to update a build signed
by a different key. To fix that, create one key and store it as a secret:

```bash
keytool -genkeypair -v -keystore debug.jks -alias androiddebugkey -keyalg RSA -keysize 2048 \
  -validity 10000 -storepass android -keypass android -dname "CN=Android Debug"
base64 -w0 debug.jks   # paste into repo secret DEBUG_KEYSTORE_BASE64
```

If you used a different password, also set `DEBUG_KEYSTORE_PASSWORD`. Never commit the `.jks`
file (it's in `.gitignore`).

## Troubleshooting

- **Blank or white screen after connecting:** your WebView is too old. Update Android System
  WebView and Chrome (see step 3).
- **"Can't reach your T3 Code server":** check that Tailscale is connected on the phone, that
  `t3 serve` is running, and that the address and port are right.
- **Signed out after a while:** sessions unused for 30 days expire. Run `t3 pair` again, then
  **Change server** and paste the new URL.
- **Debugging:** debug builds allow `chrome://inspect` from a desktop Chrome over USB.
  `adb logcat -s AgentView` shows page loads and the WebView version. Pairing tokens are redacted.

## Limitations

- No push notifications, home-screen widgets, or T3 Connect relay. Use the official app for those.
- Downloads of `blob:` URLs generated in the page aren't supported. Normal HTTP downloads go to
  *Downloads*.
- Cleartext HTTP is allowed so tailnet IPs work. Prefer HTTPS via Tailscale Serve.

## License

No license file yet. Add one (e.g. MIT) before publishing this repo. T3 Code itself is
MIT-licensed by T3 Tools, Inc., but its name and branding are not covered by that license.
