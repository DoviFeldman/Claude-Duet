# T3 Code for Android 9 (Galaxy S10)

A rebuild of the **official T3 Code mobile app** (`apps/mobile` in
[pingdotgg/t3code](https://github.com/pingdotgg/t3code)) for older phones, tested on an
Android 9 (API 28) emulator in CI before anything is released.

> Unofficial community build. Not affiliated with or endorsed by T3 Tools, Inc. The source is the
> official MIT-licensed app with the small patch in [`patches/`](patches/).

Nothing from the upstream monorepo is copied here. The workflow
[`.github/workflows/t3code-android.yml`](../.github/workflows/t3code-android.yml) checks out
pingdotgg/t3code at a pinned commit, applies `patches/*.patch`, runs `expo prebuild` and
`gradle assembleRelease`, then installs and launches the APK on an API 28 emulator.

## Install on the phone

1. Download `t3code-android9.apk` from this repo's **Releases** (tag `t3code-android-v0.1`).
2. Open it on the phone and allow **Install unknown apps** for your browser or Files app.
3. The app is called **T3 Code (A9)** (package `com.t3tools.t3code.android9`). It installs next to
   the Play Store app instead of replacing it.

## Connect it to your T3 Code server

This build has **no T3 Connect** (cloud sign-in). Add your machine directly with a pairing code:

1. On the computer or VPS that runs the agents: `t3 serve --lan` (or the desktop app with
   **Settings → Sharing & access → Network access**), then `t3 pair`. It prints an address and a
   pairing code (and a QR code).
   - Over Tailscale: `t3 serve --tailscale-serve` and `t3 pair --tailscale` (HTTPS).
2. In the app: **Add environment** → scan the QR code, or type the **Address**
   (e.g. `192.168.1.20:3773` or `100.x.y.z:3773`) and the **Code**, then press Go / ✓.
3. Paired devices stay signed in while used; after 30 idle days run `t3 pair` again.

Plain HTTP is allowed (LAN / tailnet IPs). Prefer a tailnet or HTTPS; anyone who can sniff the
connection can read the pairing code.

## Why the official app "didn't work" on Android 9

The CI job **Fetch upstream APK for comparison** downloads the newest APK that upstream mirrors
from Google Play and reads its manifest:

- `com.t3tools.t3code` 2.6.2 (versionCode 867): **minSdkVersion 24 (Android 7.0)**,
  targetSdkVersion 36, native code `arm64-v8a`, `armeabi-v7a`. The same comes from
  `apps/mobile/app.config.ts` (`expo-build-properties` → `minSdkVersion: 24`), react-native
  0.88.1 (`gradle/libs.versions.toml`: `minSdk = "24"`) and expo-modules-core 58.1.0
  (`safeExtGet("minSdkVersion", 24)`). No native dependency asks for more.
- So neither the manifest nor the code needs a newer Android. Built from the same commit with
  only the package name changed, the app installs on the API 28 emulator, renders the home
  screen, pairs with a real `t3 serve` (server 0.1.16, same commit) through the normal
  **Add environment** form, and loads the environment, with no crash in logcat.
- The block is in distribution, not in the app: the Play listing (which decides per device
  whether to offer the app, and can exclude devices or Android versions in the Play Console
  independently of the APK) and the GitHub mirror, which is a Play *beta* build. Installing this
  APK by hand avoids both. (The Play page cannot be read without JavaScript, so CI cannot show
  which device rule applies.)
- `apps/mobile-nitro` (the experimental rewrite, also mirrored as `t3code-nitro-android-*.apk`)
  needs Android 8.0 (`minSdk = 26` in `apps/mobile-nitro/android/app/build.gradle.kts`), which is
  also fine for Android 9, but it is an early preview. This build uses the main app.

## Features that don't work on Android 9

| Feature | Needs | Source |
| --- | --- | --- |
| On-device voice transcription | Android 12 (API 31) + Google speech services | `modules/t3-voice-transcription/.../T3VoiceTranscriptionModule.kt` (`SDK_INT < S` returns unavailable); `docs/user/voice-input.md`. Use **Settings → Voice → Transcribe on** a paired environment instead. |
| Material You colors | Android 12 | `isSystemColorsAvailable()` (`SDK_INT >= S`) |
| Agent Live Updates notifications | Android 16 | `t3-agent-notifications` (`SDK_INT >= 36`); "Ongoing agent activity" works on Android 8+ |
| Some native text-input styling (cursor tint, etc.) | Android 10 | guarded by `SDK_INT >= Q`, simply skipped |
| Push notifications | upstream's Firebase project + T3 Connect relay | this build has no `google-services.json` and no relay |
| T3 Connect / Clerk sign-in | upstream's Clerk instance bound to the official package/signature | disabled; use direct pairing |
| OTA updates | upstream EAS channel | disabled (`T3CODE_MOBILE_UPDATES_ENABLED=0`); rebuild to update |

## Updating

Bump `T3CODE_SHA` in the workflow, push, and check the emulator job. The APK is signed with
Expo's public debug keystore (same key every build), so new builds install over old ones.
Re-release with **Actions → T3 Code Android 9 → Run workflow**, `release_tag` set (and
`apk_from_run` to reuse an already-tested build).

No secrets are needed. To enable T3 Connect you would need your own Clerk instance and relay
(`T3CODE_CLERK_PUBLISHABLE_KEY`, `T3CODE_CLERK_JWT_TEMPLATE`, `T3CODE_RELAY_URL`, see upstream
`.env.example`); upstream's production keys are tied to the official app.

## CI artifacts

- `t3code-android9-apk`: the APK plus the merged AndroidManifest.
- `emulator-results`: screenshots (launch, pairing form, after pairing), logcat, UI dumps.
- `official-upstream-apk`: the upstream APK and its manifest summary.

## Fallback

[`webview-wrapper/`](webview-wrapper/) is a minimal WebView app (AgentView) that opens the web UI
of a self-hosted `t3 serve`. Build it with `./gradlew assembleDebug` in that folder. The workflow
builds it on every run and can smoke-test it on API 28 (`test_wrapper` input).
