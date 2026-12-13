# Less common Expo errors

Read the matching section only. Same rule as the main skill: apply a fix only when its message is in the log, then re-run the command that failed.

## Contents

- [Expo Router: unmatched route or wrong screen](#expo-router-unmatched-route-or-wrong-screen)
- [Metro: file watchers, busy port](#metro-file-watchers-busy-port)
- [iOS simulator won't boot](#ios-simulator-wont-boot)
- [Android Gradle failures](#android-gradle-failures)
- [iOS CocoaPods failures](#ios-cocoapods-failures)
- [EAS: out of memory](#eas-out-of-memory)
- [EAS: upload fails before the build starts](#eas-upload-fails-before-the-build-starts)
- [iOS credentials and provisioning](#ios-credentials-and-provisioning)
- [New Architecture incompatibilities](#new-architecture-incompatibilities)
- [Release build crashes or hangs on the splash screen](#release-build-crashes-or-hangs-on-the-splash-screen)
- [Full cache reset](#full-cache-reset)
- [Environment info](#environment-info)

## Expo Router: unmatched route or wrong screen

The "Unmatched Route" screen, or a link landing somewhere unexpected, means the URL doesn't map to a file in `app/` (or `src/app/`).

```
app/
├── _layout.tsx           # root layout
├── index.tsx             # /
├── +not-found.tsx        # custom screen for unmatched URLs
├── (auth)/               # group: organizes files, not part of the URL
│   ├── _layout.tsx
│   └── login.tsx         # /login
└── projects/
    ├── index.tsx         # /projects
    └── [id].tsx          # /projects/:id
```

- Groups `(name)` don't add a URL segment: `app/(auth)/login.tsx` matches `/login`.
- Typed-route errors after adding a file: the types are generated when the dev server starts — restart `npx expo start`.

## Metro: file watchers, busy port

`ENOSPC: System limit for number of file watchers reached` (Linux, WSL):

```bash
echo fs.inotify.max_user_watches=524288 | sudo tee -a /etc/sysctl.conf
sudo sysctl -p
```

`Port 8081 is being used by another process`: find the holder with `lsof -i :8081`. If it's a stale Metro from this project, stop that process; otherwise start on another port with `npx expo start --port 8082` (`--port 0` picks a free one).

## iOS simulator won't boot

`Unable to boot device in current state: Booted` — the simulator is already running in a bad state.

```bash
xcrun simctl shutdown all
npx expo run:ios            # or press i in the running `npx expo start`
```

`xcrun simctl erase all` wipes every simulator's apps and data — ask the user first and use it only if shutting down didn't help.

## Android Gradle failures

`Could not find com.android.tools.build:gradle`, `Could not resolve ...`, or errors after upgrading the SDK or a native library:

- CNG project (no committed `android/`): regenerate instead of patching.
  ```bash
  npx expo prebuild --clean --platform android
  npx expo run:android --no-build-cache
  ```
- Committed `android/`: `cd android && ./gradlew clean`, then `npx expo run:android --no-build-cache`. Compare `android/build.gradle` repositories and plugin versions with a fresh `npx create-expo-app` on the same SDK.
- First run `npx expo install --check`: a native library on a version the SDK doesn't expect is the usual cause.

## iOS CocoaPods failures

`pod install` errors, `Unable to find a specification for ...`, or a library's pod version conflicts:

- CNG project: `npx expo prebuild --clean --platform ios`, then `npx expo run:ios`.
- Committed `ios/`: `cd ios && pod install --repo-update`.
- Check `npx expo install --check` before touching the Podfile.

## EAS: out of memory

`Gradle build daemon disappeared unexpectedly (it may have been killed or may have crashed)` — the Node process bundling the JS was killed. Usually the bundle is very large, or a big text file (a JS module holding 1 MB+ of HTML, a JSON dump) is being treated as source. Find what's large with Expo Atlas (`EXPO_ATLAS=true npx expo start`, then Shift + M in the terminal to open the dev tools plugin menu), and move data out of the bundle.

## EAS: upload fails before the build starts

The build never appears on the dashboard. Check the size and contents of the project archive: EAS uploads everything not ignored by `.gitignore`, or by `.easignore` if one exists (it then replaces `.gitignore`, so copy its contents in first). Exclude build outputs, videos and other large files there.

## iOS credentials and provisioning

`Provisioning profile doesn't include ...`, certificate or bundle-identifier mismatches:

```bash
eas credentials            # inspect and repair certificates and profiles for a platform/profile
eas build --platform ios   # interactive run lets EAS create or fix credentials
```

Don't add `--auto-submit` while debugging — it sends the build to the store when it finishes.

## New Architecture incompatibilities

SDK 55 and later always run the New Architecture; it can't be turned off. A library crashing or failing to build with it:

- `npx expo-doctor` checks your dependencies against React Native Directory and names the problem libraries.
- Upgrade the library, or replace it with a maintained alternative.
- On SDK 54 or earlier, `"newArchEnabled": false` in app config is a temporary escape hatch — migrate before upgrading to SDK 55.

## Release build crashes or hangs on the splash screen

Works in development, fails in a store or preview build:

1. Read device logs (Xcode → Devices and Simulators → Open Console, or `adb logcat`), not Metro.
2. Reproduce production JS locally: `npx expo start --no-dev --minify`.
3. Check environment variables for the build's EAS environment (see the main skill) — an `undefined` API URL often crashes at startup.
4. Look for code that only runs in development (`__DEV__` branches, dev-only imports) and for gitignored files the build couldn't include.
5. Build release locally: `npx expo run:android --variant release` / `npx expo run:ios --configuration Release`.

## Full cache reset

Only after a targeted fix failed. macOS/Linux with npm:

```bash
rm -rf node_modules
npm cache clean --force
npm install
watchman watch-del-all
rm -fr $TMPDIR/haste-map-*
rm -rf $TMPDIR/metro-cache
npx expo start --clear
```

With Yarn workspaces, delete `node_modules` in each workspace too. For native caches add `--no-build-cache` to `npx expo run:*`, or `--clear-cache` to `eas build`.

## Environment info

```bash
npx expo-doctor            # project health
npx expo install --check   # SDK version mismatches
eas --version && eas whoami
eas diagnostics            # environment info to paste into an issue
eas build:inspect -p android -s pre-build -o ./inspect   # project as EAS sees it at a build stage
```
