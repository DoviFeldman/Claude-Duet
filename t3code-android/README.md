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

1. If a Play Store / upstream copy of T3 Code is installed, **uninstall it first**. This build
   keeps the official package name `com.t3tools.t3code` (needed for T3 Connect, see below) but is
   signed with a different key, so Android refuses to install it over the official one.
2. Download `t3code-android9.apk` from this repo's **Releases** (latest `t3code-android-v*`).
3. Open it on the phone and allow **Install unknown apps** for your browser or Files app.
   The app shows up as **T3 Code (A9)**.

## T3 Connect (sign in once, reach all your machines)

T3 Connect is enabled: the first screen offers **Sign in to T3 Connect**. Sign in with the same
T3 account you use on your computer (email code, GitHub, Google, Microsoft or Apple via the
browser). Every machine on the account (`t3 up` / desktop **Settings → Sharing & access →
T3 Connect**) then shows up and connects by itself.

How it is wired, and what was checked:

- **Config.** The build follows upstream's own recipe (`.env.example`: "`cp .env.example .env`
  enables T3 Connect against the production deployment ... public identifiers baked into official
  release builds, not secrets"): `T3CODE_CLERK_PUBLISHABLE_KEY=pk_live_Y2xlcmsudDMuY29kZXMk`
  (decodes to the Frontend API `clerk.t3.codes`), `T3CODE_CLERK_JWT_TEMPLATE=t3-relay`,
  `T3CODE_RELAY_URL=https://relay.t3.codes`. `apps/mobile/app.config.ts` passes them to the app as
  `extra.clerk.publishableKey`, `extra.clerk.jwtTemplate` and `extra.relay.url`
  (`scripts/lib/public-config.ts` maps them to `EXPO_PUBLIC_CLERK_*`). CI reads the official
  2.6.2 APK's `assets/app.config` and finds exactly these three values.
- **No Play Integrity / attestation.** The native sign-in UI is `@clerk/expo-native-components`
  1.1.3 on clerk-android 1.5.1. Its `Constants.Attestation` is marked deprecated with "The SDK no
  longer performs device attestation", there is no Play Integrity dependency, and the relay
  (`infra/relay`) authenticates with the Clerk JWT plus DPoP keys made on the device; it does not
  check the app's package or signature (it only uses the package to address FCM pushes).
- **Package name.** clerk-android finishes browser sign-in (GitHub/Google/Microsoft/Apple) on the
  redirect `clerk://<applicationId>.callback`. Upstream's Clerk instance is set up for the
  official app, so this build keeps `com.t3tools.t3code`. Email-code sign-in does not depend on
  it.
- **Signing key.** Things tied to the official Play signing certificate won't work: native
  Google one-tap (its Google OAuth Android client is bound to package + certificate, so this build
  leaves `EXPO_PUBLIC_CLERK_GOOGLE_*_CLIENT_ID` unset and Google sign-in goes through the browser
  instead) and passkeys (Android only offers a passkey to an app whose certificate the passkey domain's Digital Asset Links list, i.e. the official app).
- **Emulator (API 28).** Clerk loads the instance from `clerk.t3.codes` and renders "Continue to
  T3 Code" with the email field and Apple / GitHub / Google / Microsoft buttons. No crash. The only
  Clerk errors are the passkey autofill failing because the emulator's Google Play services are
  out of date. Tapping GitHub makes Clerk accept this build's redirect and opens
  GitHub's "Sign in to GitHub to continue to T3 Code" page in a Chrome custom tab. CI stops there:
  it never types an email address or signs in.
- **On the phone:** update **Chrome** and **Google Play services** from the Play Store first.
  Browser sign-in runs in Chrome, and the emulator's stock Android 9 Chrome is too old for
  some of GitHub's scripts.
- **Not tested in CI:** completing a sign-in (needs a real account) and push notifications.

## Connect directly (no account)

You can also add a machine directly with a pairing code:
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
  only the app name changed, the app installs on the API 28 emulator, renders the home
  screen, pairs with a real `t3 serve` (server 0.1.16, same commit) through the normal
  **Add environment** form, and loads the environment, with no crash in logcat.
- Its required hardware features are only the ones implied by its permissions (camera,
  microphone, Wi-Fi, touch, portrait screen); a Galaxy S10 has all of them.
- The block is in distribution, not in the app: the Play listing (which decides per device
  whether to offer the app, and can exclude devices or Android versions in the Play Console
  independently of the APK) and the GitHub mirror, which is a Play *beta* build. Installing this
  APK by hand avoids both. (The Play page cannot be read without JavaScript, so CI cannot show
  which device rule applies.)
- Alternative with every feature (native Google sign-in, passkeys, push): upstream attaches the
  Play-signed APK to its GitHub releases (e.g. `android-beta-*` and the nightly releases of
  pingdotgg/t3code). It is the same 2.6.2 app with minSdk 24 and arm64 code, so it should also
  sideload on an S10. It could not be run in CI because it has no x86_64 code for the emulator.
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
| Push notifications | upstream's Firebase project (`google-services.json`) | not in this build; the relay can't send FCM pushes to it |
| Native Google one-tap, passkeys | the official Play signing certificate | Google sign-in uses the browser; use email code instead of passkeys |
| OTA updates | upstream EAS channel | disabled (`T3CODE_MOBILE_UPDATES_ENABLED=0`); rebuild to update |

## Updating

Bump `T3CODE_SHA` in the workflow, push, and check the emulator job. The APK is signed with
Expo's public debug keystore (same key every build), so new builds install over old ones.
Re-release with **Actions → T3 Code Android 9 → Run workflow**, `release_tag` set (and
`apk_from_run` to reuse an already-tested build).

No secrets are needed. `CONNECT=0` in `scripts/build-official.sh` builds without T3 Connect.

## CI artifacts

- `t3code-android9-apk`: the APK plus the merged AndroidManifest.
- `emulator-results`: screenshots (launch, T3 Connect sign-in, pairing), logcat, UI dumps.
- `official-upstream-apk`: the upstream APK and its manifest summary.

## Fallback

[`webview-wrapper/`](webview-wrapper/) is a minimal WebView app (AgentView) that opens the web UI
of a self-hosted `t3 serve`. Build it with `./gradlew assembleDebug` in that folder. The workflow
builds it on every run and can smoke-test it on API 28 (`test_wrapper` input).
