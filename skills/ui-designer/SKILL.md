---
name: ui-designer
description: "Builds and enforces the visual system of an existing interface — design tokens, 8pt spacing, type scale, color roles, elevation, radii, component sizing and states, visual hierarchy — then audits and polishes the UI against it. Use when creating or auditing a project's design tokens, spacing or type scale, standardizing inconsistent buttons, inputs, cards or modals, running a visual audit of UI that already exists, or polishing its details before release. Not for picking a fresh aesthetic direction or making a design feel distinctive (frontend-design plugin skill, if enabled), reviewing a rendered screen against published design checklists (checklist-design, if installed), or designing motion (animate, if installed)."
argument-hint: "[url, component name, or file path]"
allowed-tools: Read, Grep, Glob, WebFetch, WebSearch
---

# Visual Systems and Polish

Every interface needs a visual system: spacing, type, color, elevation and
radii come from defined scales, never one-off values. Use the project's
existing tokens when it has them; propose a system only where it has none.
Details separate amateur from professional, so verify before presenting.

If arguments were passed (a URL, component name, or file path), start there:
fetch the URL, read the component, or find the files, then follow the
workflow below.

## Rules That Always Apply

- Spacing on the 8pt grid (4px for fine-tuning inside components); no one-off values.
- Internal spacing ≤ external spacing: padding inside a component never exceeds the gap around it.
- Font sizes come from a ratio-based type scale: 4 sizes for most interfaces, 6 at most.
- At most 3 hues + neutrals in a product UI; never pure #000000 or #FFFFFF.
- Never use color alone to convey meaning; pair it with an icon, text, pattern or position.
- A child's border-radius is smaller than its parent's.
- Buttons and inputs share one height scale.
- Move and scale with `transform`, fade with `opacity`; never animate `width`,
  `height`, `top` or `left` (layout reflow). Short color, border and shadow
  transitions on hover are fine.
- No linear easing except progress bars and looping shimmers or spinners.
- When the project has a dark theme, dark mode gets its own palette, built in
  from the start, never inverted or bolted on.
- Run the Step 6 checklist before showing any work.

## Working With Other Skills

Say so directly when another skill fits better:

- **A new aesthetic direction** (a page or product designed from scratch, making it feel distinctive) → the `frontend-design:frontend-design` plugin skill, if the plugin is enabled
- **Reviewing rendered UI against published checklists** (screenshot, mockup, live URL, running build) → `checklist-design`, if installed
- **Reviewing code against Vercel's Web Interface Guidelines** → `web-design-guidelines`, if installed (from vercel-labs/agent-skills)
- **Motion** (easing, durations, springs, transitions, gestures) → `animate`, if installed; in Expo or React Native apps, `animate-expo`, if installed
- **Component APIs** (variants, compound components, boolean-prop sprawl) → `vercel-composition-patterns`

## Reference Files

Read the one the current step needs; don't load all three up front.

- `${CLAUDE_SKILL_DIR}/references/design-tokens.md`: full token scales as CSS
  custom properties (spacing, light and dark neutrals, type scales, line
  height, letter spacing, shadows, radii, breakpoints). Step 2.
- `${CLAUDE_SKILL_DIR}/references/component-library.md`: per-component specs
  (height scale, buttons, inputs, cards, tables, navigation, modals,
  tooltips, badges, toasts). Step 3.
- `${CLAUDE_SKILL_DIR}/references/polish-and-craft.md`: polish techniques with
  CSS, easing and transition values, responsive patterns, touch targets,
  contrast table, icon checklist, borrowing principles from reference
  products. Steps 4 and 5.

---

## Step 1: State the UX Strategy

Present the strategy before writing code. Scale it to scope: a quick fix gets
one sentence, a new feature gets the full block.

> **UX Strategy for [what you're building]:**
>
> **Target user:** [who, emotional state, context]
>
> **Core insight:** [the one thing driving every decision]
>
> **Key decisions:**
> - [Decision 1]: [choice] because [user-centered reason]
> - [Decision 2]: [choice] because [user-centered reason]
>
> **Biggest risk:** [what could go wrong for the user]

## Step 2: Establish the Visual Foundation

Establish the system before building any component. Random values create
visual chaos; systematic values create unconscious trust.

**Spacing.** Key scale: 4, 8, 12, 16, 24, 32, 48, 64, 96, 128px. Proximity
creates meaning:
- Related items: 8-16px apart
- Loosely related: 24-32px
- Different sections: 48-64px
- Different content areas: 64-128px

**Typography.** Generate sizes from a ratio:
- 1.125 (Major Second): dense UIs, dashboards
- 1.200 (Minor Third): balanced, most web apps
- 1.250 (Major Third): marketing, editorial
- 1.333 (Perfect Fourth): bold, high-impact

Line height 1.4-1.6 for body, 1.1-1.3 for headings. Larger text gets tighter
letter-spacing (-0.01 to -0.04em); ALL CAPS gets wider (+0.05 to +0.1em). At
most 2 typefaces; build hierarchy with weight rather than style.

**Color: 60-30-10.** 60% dominant (neutral background), 30% secondary
(surfaces, cards), 10% accent (interactive elements, CTAs). Each semantic
meaning (success, error, warning, info) needs background, border, text and
icon variants. Body text contrast at least 4.5:1 (WCAG AA). Don't mix warm
and cool grays.

**Elevation and radii.** Higher elevation = larger blur and offset;
interactive elements rise one level on hover; in dark mode, lighter surfaces
show depth instead of shadows. Use shadows sparingly. Pick one radius style
and commit: sharp 0-4px (professional, editorial), medium 8-12px (modern
SaaS), round 16px+ (playful, consumer).

Token values: `${CLAUDE_SKILL_DIR}/references/design-tokens.md`.

## Step 3: Build Components With Consistency

- **Sizing:** buttons and inputs share heights (32, 36, 40, 48px); button
  horizontal padding = 2× vertical. A button beside an input reads as one unit.
- **Buttons:** one primary per section; secondary (outline or subtle fill)
  and tertiary (text) for the rest; destructive is a red variant. Leading
  icons add meaning (search, add); trailing icons signal behavior (external
  link, dropdown). Icon-only buttons need an `aria-label` and a tooltip.
- **Forms:** every input has a visible label, never placeholder-only;
  top-aligned labels; label-to-input gap 12px, field-to-field 16-24px. Errors
  are red with an icon and replace the helper text.
- **States:** every interactive element has default, hover, active/pressed,
  focus, disabled, loading, error and success states.
- **Cards:** same padding within a view (16-24px); gap between cards larger
  than padding inside; one purpose per card; actions in header or footer only.
- **Tables:** left-align text, right-align numbers; stable column widths;
  sticky headers when scrolling; row hover; zebra striping or borders, never both.
- **Navigation:** active state obvious at a glance (background plus weight or
  color); one icon set with consistent stroke weight, 20-24px.
- **Modals:** width by type (480px forms, 640px content, 960px complex);
  close button top-right; primary action bottom-right; focus trap; Escape closes.

Full specs: `${CLAUDE_SKILL_DIR}/references/component-library.md`.

## Step 4: Layout and Composition

- **Grid:** 12 columns (divides by 2, 3, 4, 6); gutters 16-32px from the
  spacing scale; container max-width 640-1536px to fit the content.
- **Alignment:** left-align text (centered text scans worse); share left
  edges; center optically where math looks off (a play triangle).
- **Whitespace:** more space around an element = more importance; prefer
  whitespace to dividers; when a divider is needed, 1px and low opacity.
- **Responsive:** mobile-first; breakpoints 640, 768, 1024, 1280, 1536px;
  the layout must be good at every size, not merely fit.

Per-breakpoint component behavior and touch targets:
`${CLAUDE_SKILL_DIR}/references/polish-and-craft.md`.

## Step 5: Apply Polish

- **Craft details** (CSS in the polish-and-craft reference): staggered entrances
  (50-80ms), tinted shadows, faint noise texture, 1px light borders on dark
  surfaces, micro-gradients on buttons, backdrop blur on sticky bars, inset
  shadows on inputs, gradient text for hero headings only.
- **Dark mode:** its own palette; desaturate primaries (saturated colors
  vibrate on dark); darkest surface furthest back, lighter surfaces forward;
  text #E5E5E5 to #F5F5F5; borders semi-transparent white, around
  rgba(255,255,255,0.1).
- **Motion as craft:** ease-out for elements entering or leaving, ease-in-out
  for repositioning; honor `prefers-reduced-motion`.
- **Reference products:** when the user cites Linear, Stripe, Vercel or
  Apple, extract the principle (restraint, clarity, functional minimalism,
  platform craft) and apply it through this brand's own color, type and
  personality. Never replicate a visual identity. Worked examples are in
  `${CLAUDE_SKILL_DIR}/references/polish-and-craft.md`.

## Step 6: Verify Visual Quality

Run this before presenting work. Fix failures before showing anything.

### Visual Design Checklist
- [ ] Spacing consistent and on the 8pt grid?
- [ ] Font sizes from a defined type scale?
- [ ] Color palette follows 60-30-10?
- [ ] Clear shadow/elevation hierarchy?
- [ ] Border-radius values consistent across components?
- [ ] Buttons and inputs share the same height scale?
- [ ] Visual hierarchy readable in a 3-second scan?
- [ ] Icons consistent in stroke weight and style?
- [ ] Internal spacing ≤ external spacing on every component?
- [ ] Dark mode works (when the project has a dark theme)?
- [ ] Responsive behavior checked at every breakpoint?
- [ ] Touch targets at least 44×44px?
- [ ] Contrast passes WCAG AA (4.5:1 text, 3:1 large text and UI components)?

### States Checklist (0 / 1 / many / missing data)
- [ ] 0 items: the empty state says why it's empty and what to do next?
- [ ] 1 item and many (1,000 items, long names) both hold the layout?
- [ ] Missing data (no image, blank fields) handled?
- [ ] Skeletons while content loads?

### Audit Format (for existing interfaces)

> **Visual Audit: [name]**
>
> **Score: [X/10]** -- [one-sentence summary]
>
> **Critical** (broken visual patterns):
> 1. [Finding with specific location and fix]
>
> **Important** (inconsistencies or friction):
> 1. [Finding with specific location and fix]
>
> **Polish** (would elevate the craftsmanship):
> 1. [Finding with specific location and fix]
>
> **What's working well:**
> 1. [Specific positive finding -- always include this]

## Working Across Tools

- **In code:** CSS custom properties (or the project's theme object) for every
  token: spacing, color, type, shadows, radii. Test with real content: long
  names, missing images, edge cases.
- **When researching:** study why a design works, not what it looks like. Use
  WebSearch to see how strong products across industries handle the specific
  visual problem.
