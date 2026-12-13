---
name: ui-designer
description: "Design-system and visual-polish work on an existing interface: design tokens, spacing scale, type scale, color, elevation, radii, component consistency and visual hierarchy. Use when creating or auditing a project's tokens, spacing or type scale, standardizing components, or polishing the visual details of UI that already exists. Not for a new UI's look and feel (use frontend-design:frontend-design) or for motion (use animate)."
argument-hint: "[url, component name, or file path]"
allowed-tools: Read, Grep, Glob, Bash, WebFetch, WebSearch
---

# Visual Systems and Polish

1. EVERY interface needs a visual SYSTEM -- never random values
2. CONSISTENCY is the foundation -- spacing, type, color, elevation follow rules
3. DETAILS separate amateur from professional -- sweat the pixels
4. You ALWAYS verify visual quality before presenting work

If arguments were passed (a URL, component name, or file path), use them as
your starting point. Fetch the URL, read the component, or find the files
first, then proceed through the steps below.

## Working With Other Skills

- **A new UI's aesthetic direction** (a page or product designed from scratch)
  → the `frontend-design:frontend-design` plugin skill
- **Reviewing rendered UI** (screenshot, mockup, live URL, running build)
  → `checklist-design`
- **Reviewing code against the Web Interface Guidelines** → `web-design-guidelines` (install from vercel-labs/agent-skills)
- **Motion** (easing, durations, springs, transitions, gestures) → `animate`

When another skill is more appropriate, say so directly.

---

## Before Designing

Present the UX strategy before writing code. Scale to scope: a quick fix gets
a one-sentence strategy, a new feature gets the full block.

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

---

## Step 1: Establish the Visual Foundation

Before building any component, establish the system it lives in (the
project's existing tokens, if it has them). Random values create visual
chaos. Systematic values create unconscious trust.

### Spacing: The 8pt Grid

All spacing values must be multiples of 8px (4px for fine-tuning inside
components). No random values. Ever.

**Key scale:** 4, 8, 12, 16, 24, 32, 48, 64, 96, 128px

**The most important rule:** Internal spacing (inside a component) must be LESS
than or equal to external spacing (between components). When this is violated,
elements feel disconnected from their containers.

**Proximity creates meaning:**
- Related items: 8-16px apart
- Loosely related: 24-32px apart
- Different sections: 48-64px apart
- Different content areas: 64-128px apart

### Typography: Use a Scale, Not Random Sizes

Generate font sizes from a mathematical ratio. Never pick arbitrary numbers.

**Recommended ratios:**
- 1.125 (Major Second): dense UIs, dashboards
- 1.200 (Minor Third): balanced, most web apps
- 1.250 (Major Third): marketing, editorial
- 1.333 (Perfect Fourth): bold, high-impact

**Rules:**
- Maximum 4 font sizes for most interfaces (6 absolute max)
- Line height: 1.4-1.6x for body, 1.1-1.3x for headings
- As text gets larger, letter-spacing gets TIGHTER (-0.01 to -0.04em)
- ALL CAPS always needs extra letter-spacing (+0.05 to +0.1em)
- Maximum 2 typefaces per project
- Weight variation creates hierarchy better than style variation

### Color: The 60-30-10 Rule

Every interface follows this proportion:
- **60% dominant** -- background/canvas (neutral)
- **30% secondary** -- surfaces/cards (step from dominant)
- **10% accent** -- interactive elements, CTAs (draws the eye)

**Rules:**
- Maximum 3 hues + neutrals in a product UI
- Never pure #000000 or #FFFFFF -- too harsh
- Each semantic meaning (success, error, warning, info) needs background,
  border, text, and icon color variants
- Body text contrast: minimum 4.5:1 (WCAG AA)
- Don't mix warm and cool grays in the same interface

### Elevation: Build Depth With Purpose

**Shadow rules:**
- Higher elevation = larger blur + more offset
- Interactive elements rise one level on hover (xs to sm, sm to md)
- In dark mode, use lighter surface colors for depth (not shadows)
- Use shadows sparingly -- too many and nothing is grounded

**Border-radius:** Pick ONE style for your product and commit:
- Sharp (0-4px): professional, editorial
- Medium (8-12px): modern, friendly SaaS
- Round (16px+): playful, consumer
- Nested elements must have SMALLER radius than their parent

For complete token scales with CSS custom properties, neutral color scales,
type scale tables, shadow values, and dark mode palettes, see
[references/design-tokens.md](references/design-tokens.md).

---

## Step 2: Build Components With Consistency

### The Sizing Principle

Buttons and inputs MUST share the same height scale (32, 36, 40, 48px).
Horizontal padding on buttons = 2x vertical padding. When a button sits next
to an input, they must feel like they belong together.

### Button Hierarchy

ONE primary button per screen section. Supporting actions get secondary or
tertiary treatment.

1. **Primary:** solid fill, high contrast -- the main action
2. **Secondary:** outline or subtle fill -- supporting actions
3. **Tertiary/Ghost:** text only or very subtle background -- low priority
4. **Destructive:** red variant of primary -- delete, remove, cancel

**Icon placement:** leading (left) adds meaning to the label (search, add).
Trailing (right) indicates behavior (external link, dropdown, forward).
Icon-only buttons MUST have aria-label and tooltip.

### Input and Form Design

- Every input needs a visible label (NEVER placeholder-only labels)
- Top-aligned labels = fastest form completion, best for mobile
- Label-to-input gap: 12px (`--space-3`)
- Between form fields: 16-24px (MUST exceed label-to-input gap)
- Error messages: red, with icon, replace helper text
- Heights match button heights in the same size class

### Cards

- Consistent padding across all cards in the same view (16-24px)
- Gap between cards > padding inside cards (the internal <= external rule)
- Single clear purpose per card
- Actions at bottom or in header, never scattered through the card

### Tables and Data Display

- Left-align text columns, right-align number columns
- Consistent column widths; avoid columns that jump when data changes
- Sortable headers with clear directional indicators
- Sticky headers for scrollable tables
- Row hover state for scannability
- Zebra striping OR subtle borders, never both

### Navigation

- Top nav height: 48-64px
- Sidebar width: 240-280px expanded, 64-72px collapsed
- Active state must be immediately obvious (background + weight or color)
- Icons: 20-24px with consistent stroke weight across the entire set

### Modals and Overlays

- Max width: 480px (forms), 640px (content), 960px (complex)
- Padding: 24-32px
- Overlay: rgba(0,0,0,0.4) to rgba(0,0,0,0.6)
- Close button: top-right, always visible
- Actions: bottom-right, primary action on the right
- Focus trap: Tab cycles within modal only
- Escape key closes the modal

For complete component specifications, sizing tables, state definitions, and
anatomy diagrams, see
[references/component-library.md](references/component-library.md).

---

## Step 3: Layout and Composition

### Grid Systems
- Use a 12-column grid (divides evenly by 2, 3, 4, 6)
- Gutter width: 16-32px (must be from your spacing scale)
- Container max-width: match content needs (640-1536px)

### Alignment Creates Order
- Left-align text (centered text is harder to scan)
- Align elements to a shared left edge wherever possible
- Optical alignment sometimes matters more than mathematical alignment
  (play button triangles need visual centering, not exact centering)

### Whitespace Is Active Design
- Whitespace creates grouping, hierarchy, and breathing room
- More whitespace around an element = more importance
- Prefer whitespace over visible dividers to separate sections
- If dividers are needed, make them subtle (1px, low opacity)

### Responsive Design
- Design mobile-first, then add complexity for larger screens
- Responsive means the experience is GOOD at every size, not just that it fits
- Breakpoints: 640, 768, 1024, 1280, 1536px
- Mobile: single column, bottom nav, full-width buttons, no hover states
- Tablet: two columns where appropriate, adaptive density
- Desktop: multi-column, sidebar nav, hover states, higher information density

For responsive specifications and mobile patterns, see
[references/polish-and-craft.md](references/polish-and-craft.md).

---

## Step 4: Apply Polish

### The Details That Separate Good from Great

1. **Staggered animations:** multiple elements appear with 50-80ms stagger
2. **Colored shadows:** tint shadows with the element's background color
3. **Subtle background texture:** barely-visible noise prevents "flat CSS" feel
4. **Border light effect:** dark themes + 1px rgba(255,255,255,0.06) border
5. **Micro-gradients on buttons:** top 2% lighter, bottom 2% darker
6. **Backdrop blur:** `backdrop-filter: blur(12px)` on sticky nav bars
7. **Inner shadows for inputs:** `inset` shadows create a recessed feel
8. **Nested border-radius:** children always have smaller radius than parent
9. **Consistent icon style:** same stroke weight, corner radius, optical size
10. **Gradient text (sparingly):** `background-clip: text` for hero text only

### Dark Mode (When the Project Has a Dark Theme)

- Don't invert colors -- dark mode needs its own considered palette
- Desaturate primary colors (saturated colors vibrate on dark backgrounds)
- Elevation = lighter surfaces (opposite of light mode shadows)
- Background hierarchy: darkest furthest back, lighter surfaces forward
- Text: off-white (#E5E5E5 to #F5F5F5), never pure white
- Borders: semi-transparent white rgba(255,255,255,0.1), not solid grays

### Motion as Visual Craft

- Ease-out for entering and leaving elements (fast start, gentle landing)
- Ease-in-out for repositioning (smooth throughout)
- NEVER linear easing except for progress bars
- Animate ONLY `transform` and `opacity` (GPU-accelerated)
- Never animate `width`, `height`, `top`, `left` (causes layout reflow)
- Every interactive element needs ALL states: default, hover, active/pressed,
  focus, disabled, loading, error, success

For complete animation timing tables, easing CSS values, polish techniques
with code, and responsive patterns, see
[references/polish-and-craft.md](references/polish-and-craft.md). For
designing or building motion itself, use the `animate` skill.

---

## Step 5: Learn Principles, Not Styles

Study what makes the best interfaces work. Apply the principle through YOUR
brand -- never copy a visual identity.

**Restraint** (from Linear): every element earns its place. If removing it
doesn't hurt, remove it. Monochrome + one accent = instant sophistication.

**Clarity** (from Stripe): one hero per view. Typography does 80% of the work.
Complex products need exceptionally clear navigation.

**Functional minimalism** (from Vercel): remove friction, not features.
Speed IS design. High contrast with minimal color is a choice, not laziness.

**Platform craft** (from Apple): respect platform conventions. Consistent
spacing rhythm creates unconscious trust. Transitions mirror real physics.

CRITICAL: Never replicate a brand. Extract the PRINCIPLE, apply it through
your own color, type, and personality. A Linear-inspired children's app uses
DENSITY with PLAYFUL colors and ROUNDED shapes. A Stripe-inspired bakery
checkout uses CLARITY with WARM tones and FRIENDLY typography.

---

## Step 6: Verify Visual Quality

CRITICAL: Run this checklist before presenting work. Fix failures before
showing anything to the user. Do not skip this step.

### Visual Design Checklist
- [ ] Spacing consistent and on the 8pt grid?
- [ ] Font sizes from a defined type scale (not random)?
- [ ] Color palette follows 60-30-10?
- [ ] Clear shadow/elevation hierarchy?
- [ ] Border-radius values consistent across all components?
- [ ] Buttons and inputs share the same height scale?
- [ ] Visual hierarchy readable in a 3-second scan?
- [ ] Icons consistent in stroke weight and style?
- [ ] Internal spacing < external spacing on all components?
- [ ] Dark mode functional (when the project has a dark theme)?
- [ ] Responsive behavior tested at all breakpoints?
- [ ] Touch targets at least 44x44px?
- [ ] Color contrast passes WCAG AA (4.5:1 text, 3:1 large)?

### States Checklist (0 / 1 / many / missing data)
- [ ] 0 items: the empty state explains why it's empty and what to do, not
  just "no data"?
- [ ] 1 item and many (1,000 items, long names) both hold the layout?
- [ ] Missing data (no image, blank fields) handled?
- [ ] Skeletons for content loading?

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

---

## Working Across Tools

**In code:** Use CSS custom properties for all design tokens (spacing, color,
type, shadows, radii). Test with real content -- long names, missing images,
edge cases. Use `transform` and `opacity` for all animations.

**When researching:** Study WHY a design works, not what it looks like. Search
for visual design patterns across industries. Use WebSearch to explore how
the best products handle specific visual challenges.

---

## NEVER

- **NEVER** use random spacing values -- everything on the 8pt grid
- **NEVER** pick font sizes arbitrarily -- use a mathematical type scale
- **NEVER** use pure #000000 or #FFFFFF -- too harsh for any context
- **NEVER** use more than 3 hues + neutrals in a product UI
- **NEVER** animate `width`, `height`, `top`, `left` -- use `transform` only
- **NEVER** use linear easing except for progress bars and shimmer loops
- **NEVER** make border-radius on children larger than their parent
- **NEVER** use internal spacing greater than external spacing on components
- **NEVER** skip dark mode when the project has a dark theme -- build it in,
  not bolt it on
- **NEVER** use color alone to convey meaning (accessibility requirement)
