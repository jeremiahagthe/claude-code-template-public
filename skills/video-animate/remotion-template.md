# Remotion Project Template

Files for scaffolding the Remotion project in the `remotion/` folder inside this skill's folder. Write
each block to the path in its heading, relative to that folder.

## Contents
- [package.json](#packagejson): exact versions; every `@remotion/*` on the same version as `remotion`
- [tsconfig.json](#tsconfigjson)
- [remotion.config.ts](#remotionconfigts)
- [src/index.ts](#srcindexts): entry point (`registerRoot`)
- [src/fonts.ts](#srcfontsts): brand fonts from Google Fonts
- [src/Root.tsx](#srcroottsx): shell plus the per-run generated pattern
- [src/themes/dark.ts](#srcthemesdarkts) and [src/themes/light.ts](#srcthemeslightts)
- [Component Interface Contract](#component-interface-contract): props of every component
- [Project Structure Summary](#project-structure-summary)

---

## package.json

```json
{
  "name": "video-animate-remotion",
  "version": "1.0.0",
  "private": true,
  "scripts": {
    "start": "npx remotion studio src/index.ts",
    "build": "npx remotion render src/index.ts",
    "upgrade": "npx remotion upgrade"
  },
  "dependencies": {
    "@remotion/cli": "4.0.242",
    "@remotion/google-fonts": "4.0.242",
    "@remotion/player": "4.0.242",
    "react": "18.3.1",
    "react-dom": "18.3.1",
    "remotion": "4.0.242"
  },
  "devDependencies": {
    "@types/react": "18.3.12",
    "@types/react-dom": "18.3.1",
    "typescript": "5.7.3"
  }
}
```

Exact versions only (no `^`/`~`), and every `@remotion/*` package on the same version as `remotion`.

---

## tsconfig.json

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "commonjs",
    "jsx": "react-jsx",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "forceConsistentCasingInFileNames": true,
    "resolveJsonModule": true,
    "outDir": "./dist",
    "rootDir": "./src",
    "baseUrl": ".",
    "paths": {
      "@components/*": ["src/components/*"],
      "@themes/*": ["src/themes/*"]
    }
  },
  "include": ["src/**/*"],
  "exclude": ["node_modules", "dist"]
}
```

---

## remotion.config.ts

```ts
import { Config } from "@remotion/cli/config";

Config.setVideoImageFormat("png");
Config.setOverwriteOutput(true);
```

---

## src/index.ts

The entry point passed to `npx remotion render` / `npx remotion studio`. Written once, never
regenerated.

```ts
import { registerRoot } from "remotion";
import { RemotionRoot } from "./Root";
import "./fonts";

registerRoot(RemotionRoot);
```

---

## src/fonts.ts

Loads the brand fonts named in `video-config.json` (`brand.heading_font`, `brand.body_font`),
so the family names in the themes resolve at render time. Import path = Google Fonts family
name without spaces. DM Serif Display ships only weight 400; `loadFont` throws on a weight a
font doesn't have. The `latin` subset covers Finnish (ä, ö, å).

```ts
import { loadFont as loadHeading } from "@remotion/google-fonts/DMSerifDisplay";
import { loadFont as loadBody } from "@remotion/google-fonts/DMSans";

loadHeading("normal", { weights: ["400"], subsets: ["latin"] });
loadBody("normal", { weights: ["400", "500", "600", "700", "800"], subsets: ["latin"] });
```

A brand font that isn't on Google Fonts: put the file in `public/` and load it with
`loadFont({ family, url: staticFile("<file>") })` from `@remotion/fonts` (same version as `remotion`).

---

## src/Root.tsx

The Root component registers all compositions. SKILL.md Step 4 regenerates it each run with
one `<Composition>` per approved moment. Composition ids may contain only letters, numbers and `-`
(`001-counter`, never `001_counter`).

**Shell (before any compositions are added):**

```tsx
import React from "react";
import { Composition } from "remotion";

// Compositions are dynamically registered here by the pipeline.
// Do not edit manually — this file is regenerated each run.

export const RemotionRoot: React.FC = () => {
  return (
    <>
      {/* Example (replaced by pipeline):
      <Composition
        id="001-counter"
        component={Counter001}
        durationInFrames={165}
        fps={30}
        width={1920}
        height={1080}
      />
      */}
    </>
  );
};
```

**Generated example (after moment detection):**

```tsx
import React from "react";
import { Composition } from "remotion";
import { AnimatedCounter } from "./components/AnimatedCounter";
import { Flowchart } from "./components/Flowchart";
import { SubtitleTrack } from "./components/SubtitleTrack";
import { darkTheme } from "./themes/dark";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="001-counter"
        component={AnimatedCounter}
        durationInFrames={165}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          targetNumber: 47,
          unit: "%",
          label: "conversion rate increase",
          theme: darkTheme,
        }}
      />
      <Composition
        id="002-flowchart"
        component={Flowchart}
        durationInFrames={210}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          nodes: [
            { label: "Research", icon: "🔍" },
            { label: "Design", icon: "🎨" },
            { label: "Build", icon: "🔨" },
            { label: "Ship", icon: "🚀" },
          ],
          theme: darkTheme,
        }}
      />
      <Composition
        id="003-subtitles"
        component={SubtitleTrack}
        durationInFrames={9000}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          segments: [],
          keywords: [],
          theme: darkTheme,
        }}
      />
    </>
  );
};
```

The subtitle segments and keywords come in at render time with
`--props=<absolute path to subtitle_props.json>`; input props override `defaultProps`, so Root.tsx
stays small however long the transcript is.

---

## src/themes/dark.ts

```ts
export interface Theme {
  name: "dark" | "light";
  background: string;
  backgroundTransparent: string;
  surface: string;
  surfaceElevated: string;
  text: string;
  textSecondary: string;
  textMuted: string;
  primary: string;
  primaryLight: string;
  secondary: string;
  secondaryLight: string;
  accent: string;
  success: string;
  warning: string;
  error: string;
  border: string;
  headingFont: string;
  bodyFont: string;
  shadow: string;
}

export const darkTheme: Theme = {
  name: "dark",
  background: "rgba(0, 0, 0, 0)",
  backgroundTransparent: "transparent",
  surface: "rgba(20, 20, 30, 0.92)",
  surfaceElevated: "rgba(30, 30, 45, 0.95)",
  text: "#FFFFFF",
  textSecondary: "#B0B0C0",
  textMuted: "#707080",
  primary: "#E8620E",
  primaryLight: "#FF8A3D",
  secondary: "#0E5C58",
  secondaryLight: "#14A89E",
  accent: "#FFB347",
  success: "#4ADE80",
  warning: "#FBBF24",
  error: "#F87171",
  border: "rgba(255, 255, 255, 0.12)",
  headingFont: "DM Serif Display",
  bodyFont: "DM Sans",
  shadow: "0 8px 32px rgba(0, 0, 0, 0.5)",
};
```

---

## src/themes/light.ts

```ts
import type { Theme } from "./dark";

export const lightTheme: Theme = {
  name: "light",
  background: "rgba(0, 0, 0, 0)",
  backgroundTransparent: "transparent",
  surface: "rgba(255, 255, 255, 0.95)",
  surfaceElevated: "rgba(245, 245, 250, 0.98)",
  text: "#1A1A2E",
  textSecondary: "#4A4A5A",
  textMuted: "#8A8A9A",
  primary: "#E8620E",
  primaryLight: "#FF8A3D",
  secondary: "#0E5C58",
  secondaryLight: "#14A89E",
  accent: "#D4860A",
  success: "#16A34A",
  warning: "#CA8A04",
  error: "#DC2626",
  border: "rgba(0, 0, 0, 0.10)",
  headingFont: "DM Serif Display",
  bodyFont: "DM Sans",
  shadow: "0 8px 32px rgba(0, 0, 0, 0.12)",
};
```

---

## Component Interface Contract

All components accept a `theme` prop of type `Theme` plus their own content props.

### AnimatedCounter
```ts
interface AnimatedCounterProps {
  targetNumber: number;
  unit?: string;          // "%", "€", "$", "x", "k", etc.
  label: string;          // description below the number
  prefix?: string;        // text before number, e.g. "+"
  decimals?: number;      // decimal places (default: 0)
  theme: Theme;
}
```

### Flowchart
```ts
interface FlowchartNode {
  label: string;
  icon?: string;          // emoji or text
  description?: string;   // optional sub-label
}

interface FlowchartProps {
  nodes: FlowchartNode[];        // 2-8 nodes
  direction?: "horizontal" | "vertical";  // default: horizontal
  theme: Theme;
}
```

### Comparison
```ts
interface ComparisonSide {
  title: string;
  items: string[];        // bullet points
  highlight?: boolean;    // true = this is the "winner" side
}

interface ComparisonProps {
  left: ComparisonSide;
  right: ComparisonSide;
  vsLabel?: string;       // default: "VS"
  theme: Theme;
}
```

### QuoteCard
```ts
interface QuoteCardProps {
  quote: string;
  attribution?: string;    // who said it
  emphasizeWords?: string[]; // words to highlight in primary color
  theme: Theme;
}
```

### BulletList
```ts
interface BulletListProps {
  title?: string;
  items: string[];         // 2-8 items
  ordered?: boolean;       // numbered vs bullet (default: false)
  theme: Theme;
}
```

### SubtitleTrack
```ts
interface SubtitleSegment {
  start: number;          // seconds
  end: number;            // seconds
  text: string;
  words?: { word: string; start: number; end: number }[];
}

interface SubtitleTrackProps {
  segments: SubtitleSegment[];
  keywords?: string[];     // words to highlight with primary color + bold
  maxLines?: number;       // default: 2
  position?: "bottom" | "top";  // default: "bottom"
  theme: Theme;
}
```

---

## Project Structure Summary

```
remotion/            (inside the skill folder)
├── package.json
├── tsconfig.json
├── remotion.config.ts
└── src/
    ├── index.ts          (entry: registerRoot)
    ├── fonts.ts          (brand fonts)
    ├── Root.tsx
    ├── components/
    │   ├── AnimatedCounter.tsx
    │   ├── Flowchart.tsx
    │   ├── Comparison.tsx
    │   ├── QuoteCard.tsx
    │   ├── BulletList.tsx
    │   └── SubtitleTrack.tsx
    └── themes/
        ├── dark.ts
        └── light.ts
```
