---
name: expo-troubleshoot
description: Diagnoses and fixes common Expo/React Native build errors, EAS issues, and mobile development problems. Use on an Expo error, a failed EAS build, a React Native crash, a mobile build issue, or a Metro bundler problem.
---

# Expo Troubleshoot Skill

## Purpose

Diagnose and fix common Expo/React Native issues, including EAS build failures, Metro bundler errors, and platform-specific bugs. Adapt the monorepo import-path examples below to your project's actual package names.

## Typical Mobile Stack Assumed by Examples

- **Expo SDK**: 54+
- **React Native**: 0.81+
- **Navigation**: Expo Router
- **Styling**: NativeWind (Tailwind for RN)
- **Data**: TanStack Query + Supabase (or your backend)
- **Build**: EAS Build

Read these from the project's `CLAUDE.md` and `apps/mobile/package.json` before assuming anything.

## Common Issues & Fixes

### 1. Module Resolution Errors

**Error:**
```
Unable to resolve module @your-org/shared
```

**Diagnosis:**
- Monorepo package not properly linked
- Missing dependency in package.json
- Metro bundler cache issue

**Fix:**
```bash
# 1. Clear all caches
cd apps/mobile
rm -rf node_modules .expo
cd ../..
rm -rf node_modules
npm install

# 2. Clear Metro cache
cd apps/mobile
npx expo start --clear

# 3. Verify package.json has shared package
# apps/mobile/package.json should have:
# "dependencies": {
#   "@your-org/shared": "*"
# }
```

**metro.config.js fix:**
```javascript
const { getDefaultConfig } = require('expo/metro-config');
const path = require('path');

const projectRoot = __dirname;
const workspaceRoot = path.resolve(projectRoot, '../..');

const config = getDefaultConfig(projectRoot);

// Watch all files in the monorepo
config.watchFolders = [workspaceRoot];

// Let Metro know where to resolve packages
config.resolver.nodeModulesPaths = [
  path.resolve(projectRoot, 'node_modules'),
  path.resolve(workspaceRoot, 'node_modules'),
];

module.exports = config;
```

### 2. EAS Build Failures

**Error:**
```
Build failed: Command failed: gradlew :app:bundleRelease
```

**Diagnosis Steps:**
```bash
# Check EAS build status
eas build:list --limit 5

# View specific build logs
eas build:view <build-id>

# Check eas.json configuration
cat apps/mobile/eas.json
```

**Common Fixes:**

**a) Missing environment variables:**
```json
// eas.json
{
  "build": {
    "production": {
      "env": {
        "EXPO_PUBLIC_SUPABASE_URL": "https://xxx.supabase.co",
        "EXPO_PUBLIC_SUPABASE_ANON_KEY": "xxx"
      }
    }
  }
}
```

**b) iOS provisioning issues:**
```bash
# Re-configure credentials
eas credentials

# Or rebuild and let EAS manage credentials; --auto-submit also submits
# to the store when the build completes
eas build --platform ios --auto-submit
```

### 3. NativeWind/Tailwind Not Working

**Symptoms:**
- Styles not applying
- `className` prop has no effect
- Errors about `nativewind`

**Fix:**

**1. Check babel.config.js:**
```javascript
module.exports = function (api) {
  api.cache(true);
  return {
    presets: [
      ['babel-preset-expo', { jsxImportSource: 'nativewind' }],
      'nativewind/babel',
    ],
  };
};
```

**2. Check tailwind.config.js:**
```javascript
/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './app/**/*.{js,jsx,ts,tsx}',
    './src/**/*.{js,jsx,ts,tsx}',
  ],
  presets: [require('nativewind/preset')],
  theme: {
    extend: {},
  },
  plugins: [],
};
```

**3. Check global.css:**
```css
@tailwind base;
@tailwind components;
@tailwind utilities;
```

**4. Import in _layout.tsx:**
```tsx
import '../global.css';
```

### 4. Supabase Auth Issues

**Error:**
```
AuthApiError: Invalid login credentials
```

**Diagnosis:**
```typescript
// Check if Supabase client is initialized correctly
console.log('Supabase URL:', process.env.EXPO_PUBLIC_SUPABASE_URL);
```

**Fix for AsyncStorage:**
```typescript
// apps/mobile/src/lib/supabase.ts
import 'react-native-url-polyfill/auto';
import { createClient } from '@supabase/supabase-js';
import AsyncStorage from '@react-native-async-storage/async-storage';

const supabaseUrl = process.env.EXPO_PUBLIC_SUPABASE_URL!;
const supabaseAnonKey = process.env.EXPO_PUBLIC_SUPABASE_ANON_KEY!;

export const supabase = createClient(supabaseUrl, supabaseAnonKey, {
  auth: {
    storage: AsyncStorage,
    autoRefreshToken: true,
    persistSession: true,
    detectSessionInUrl: false, // Important for mobile!
  },
});
```

### 5. Expo Router Navigation Errors

**Error:**
```
Error: Couldn't find a route for pathname
```

**Diagnosis:**
- File not in correct location in `app/` directory
- Missing `_layout.tsx` file
- Incorrect file naming

**Fix:**
```
app/
├── _layout.tsx           # Root layout
├── index.tsx             # Home screen (/)
├── (auth)/
│   ├── _layout.tsx       # Auth group layout
│   ├── login.tsx         # /login
│   └── register.tsx      # /register
├── (app)/
│   ├── _layout.tsx       # App group layout (with tabs)
│   ├── (tabs)/
│   │   ├── _layout.tsx   # Tab layout
│   │   ├── index.tsx     # Tab 1
│   │   └── projects.tsx  # Tab 2
│   └── projects/
│       └── [id].tsx      # Dynamic route /projects/:id
```

### 6. Image/Camera Issues

**Error:**
```
Error: Camera permissions not granted
```

**Fix app.json:**
```json
{
  "expo": {
    "plugins": [
      [
        "expo-camera",
        {
          "cameraPermission": "Allow $(PRODUCT_NAME) to access your camera"
        }
      ],
      [
        "expo-image-picker",
        {
          "photosPermission": "Allow $(PRODUCT_NAME) to access your photos"
        }
      ]
    ]
  }
}
```

**Request permissions:**
```typescript
import * as ImagePicker from 'expo-image-picker';

async function requestPermissions() {
  const { status } = await ImagePicker.requestMediaLibraryPermissionsAsync();
  if (status !== 'granted') {
    Alert.alert(
      t('permissions.title'),
      t('permissions.photo_library_message')
    );
    return false;
  }
  return true;
}
```

### 7. TypeScript Errors

**Error:**
```
Cannot find module '@your-org/shared' or its corresponding type declarations
```

**Fix tsconfig.json:**
```json
{
  "extends": "expo/tsconfig.base",
  "compilerOptions": {
    "strict": true,
    "paths": {
      "@/*": ["./src/*"],
      "@your-org/shared": ["../../packages/shared/src"],
      "@your-org/shared/*": ["../../packages/shared/src/*"]
    }
  },
  "include": [
    "**/*.ts",
    "**/*.tsx",
    ".expo/types/**/*.ts",
    "expo-env.d.ts"
  ]
}
```

### 8. Metro Bundler Crashes

**Error:**
```
ENOSPC: System limit for number of file watchers reached
```

**Fix (Linux/WSL):**
```bash
echo fs.inotify.max_user_watches=524288 | sudo tee -a /etc/sysctl.conf
sudo sysctl -p
```

**Fix (General):**
```bash
# Restart Metro with clear cache
npx expo start --clear

# Or, if Metro is stuck, kill whatever holds its port and restart
lsof -ti :8081 | xargs kill
npm run dev
```

### 9. iOS Simulator Issues

**Error:**
```
Unable to boot device in current state: Booted
```

**Fix:**
```bash
# Kill all simulators
xcrun simctl shutdown all

# Erase all simulators (nuclear option)
xcrun simctl erase all

# Start fresh
npx expo start --ios
```

### 10. Android Emulator Issues

**Error:**
```
Could not find com.android.tools.build:gradle
```

**Fix:**
```bash
# Clean Android build
cd apps/mobile/android
./gradlew clean

# Or from project root
cd apps/mobile
npx expo run:android --no-build-cache
```

## Diagnostic Commands

```bash
# Check Expo version
npx expo --version

# Check environment
npx expo-doctor

# List installed packages
npx expo install --check

# View Metro bundler info
npx react-native info

# Check EAS CLI
eas --version
eas whoami

# Check build status
eas build:list --limit 5

# View credentials
eas credentials
```

## EAS Build Troubleshooting Checklist

- [ ] `eas.json` exists and is valid JSON
- [ ] `app.json` has correct `slug` and `name`
- [ ] Environment variables set in EAS secrets or eas.json
- [ ] iOS: Bundle identifier is unique
- [ ] Android: Package name matches
- [ ] All native dependencies have expo config plugins
- [ ] No hardcoded localhost URLs
- [ ] Correct Expo SDK version

## Quick Fixes Summary

| Issue | Quick Fix |
|-------|-----------|
| Module not found | `rm -rf node_modules && npm install` |
| Metro cache | `npx expo start --clear` |
| EAS build fail | Check `eas build:view <id>` logs |
| NativeWind not working | Check babel.config.js presets |
| Supabase auth | Set `detectSessionInUrl: false` |
| Permissions | Add to app.json plugins |
| TypeScript paths | Update tsconfig.json paths |
