# Remotion Components Reference

Complete source of the six overlay components. On first run, write each block to
`src/components/<Name>.tsx` in the `remotion/` folder inside this skill's folder. Props are summarised
in remotion-template.md → Component Interface Contract.

## Contents
- [AnimatedCounter.tsx](#animatedcountertsx): counts up to a number with unit and label (`counter`)
- [Flowchart.tsx](#flowcharttsx): 2–8 connected step nodes, horizontal or vertical (`flowchart`)
- [Comparison.tsx](#comparisontsx): two sides with bullet items and a VS badge (`comparison`)
- [QuoteCard.tsx](#quotecardtsx): a key statement with emphasized words (`quote`)
- [BulletList.tsx](#bulletlisttsx): staggered list of 2–8 items (`bulletlist`)
- [SubtitleTrack.tsx](#subtitletracktsx): full-length word-highlighted subtitles (`subtitles`)

---

## AnimatedCounter.tsx

Animates from 0 to a target number with spring easing. Displays unit and label.

```tsx
import React from "react";
import {
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  spring,
  Easing,
} from "remotion";
import type { Theme } from "../themes/dark";

interface AnimatedCounterProps {
  targetNumber: number;
  unit?: string;
  label: string;
  prefix?: string;
  decimals?: number;
  theme: Theme;
}

export const AnimatedCounter: React.FC<AnimatedCounterProps> = ({
  targetNumber,
  unit = "",
  label,
  prefix = "",
  decimals = 0,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  // Fade in the container
  const containerOpacity = interpolate(frame, [0, 15], [0, 1], {
    extrapolateRight: "clamp",
  });

  // Scale entrance
  const containerScale = spring({
    frame,
    fps,
    config: { damping: 12, stiffness: 100, mass: 0.8 },
  });

  // Number counting animation with spring
  const countProgress = spring({
    frame: frame - 10,
    fps,
    config: { damping: 30, stiffness: 80, mass: 1 },
  });

  const currentNumber = interpolate(countProgress, [0, 1], [0, targetNumber]);
  const displayNumber = currentNumber.toFixed(decimals);

  // Label fade in after number
  const labelOpacity = interpolate(frame, [25, 40], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const labelTranslateY = interpolate(frame, [25, 40], [20, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Fade out near the end
  const fadeOut = interpolate(
    frame,
    [durationInFrames - 15, durationInFrames],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  // Glow pulse on the number
  const glowIntensity = interpolate(
    frame,
    [30, 45, 60],
    [0, 0.6, 0.3],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        opacity: containerOpacity * fadeOut,
        background: "transparent",
      }}
    >
      <div
        style={{
          transform: `scale(${containerScale})`,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          padding: "48px 80px",
          borderRadius: 24,
          background: theme.surface,
          border: `1px solid ${theme.border}`,
          boxShadow: theme.shadow,
        }}
      >
        {/* Number */}
        <div
          style={{
            fontFamily: theme.headingFont,
            fontSize: 120,
            fontWeight: 700,
            color: theme.primary,
            lineHeight: 1,
            letterSpacing: "-0.02em",
            textShadow: `0 0 ${40 * glowIntensity}px ${theme.primary}`,
          }}
        >
          {prefix}
          {displayNumber}
          <span
            style={{
              fontSize: 64,
              color: theme.primaryLight,
              marginLeft: 4,
            }}
          >
            {unit}
          </span>
        </div>

        {/* Label */}
        <div
          style={{
            fontFamily: theme.bodyFont,
            fontSize: 32,
            color: theme.textSecondary,
            marginTop: 16,
            opacity: labelOpacity,
            transform: `translateY(${labelTranslateY}px)`,
            textTransform: "uppercase",
            letterSpacing: "0.08em",
          }}
        >
          {label}
        </div>
      </div>
    </div>
  );
};
```

---

## Flowchart.tsx

Self-building flowchart with sequential node reveals and animated connectors.

```tsx
import React from "react";
import {
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  spring,
} from "remotion";
import type { Theme } from "../themes/dark";

interface FlowchartNode {
  label: string;
  icon?: string;
  description?: string;
}

interface FlowchartProps {
  nodes: FlowchartNode[];
  direction?: "horizontal" | "vertical";
  theme: Theme;
}

export const Flowchart: React.FC<FlowchartProps> = ({
  nodes,
  direction = "horizontal",
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const isHorizontal = direction === "horizontal";

  // Timing: stagger each node by ~20 frames
  const staggerDelay = 20;
  const totalBuildFrames = nodes.length * staggerDelay + 30;

  // Fade out near the end
  const fadeOut = interpolate(
    frame,
    [durationInFrames - 15, durationInFrames],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  const containerOpacity = interpolate(frame, [0, 10], [0, 1], {
    extrapolateRight: "clamp",
  });

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        opacity: containerOpacity * fadeOut,
        background: "transparent",
      }}
    >
      <div
        style={{
          display: "flex",
          flexDirection: isHorizontal ? "row" : "column",
          alignItems: "center",
          gap: 0,
          padding: "40px 60px",
          borderRadius: 24,
          background: theme.surface,
          boxShadow: theme.shadow,
          border: `1px solid ${theme.border}`,
        }}
      >
        {nodes.map((node, index) => {
          const nodeStartFrame = 10 + index * staggerDelay;

          // Node scale entrance
          const nodeScale = spring({
            frame: frame - nodeStartFrame,
            fps,
            config: { damping: 12, stiffness: 120, mass: 0.6 },
          });

          const nodeOpacity = interpolate(
            frame,
            [nodeStartFrame, nodeStartFrame + 8],
            [0, 1],
            { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
          );

          // Connector line growth
          const connectorProgress = interpolate(
            frame,
            [nodeStartFrame - 5, nodeStartFrame + 10],
            [0, 1],
            { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
          );

          // Highlight the active node
          const isActive =
            frame >= nodeStartFrame && frame < nodeStartFrame + staggerDelay + 15;
          const highlightOpacity = isActive ? 1 : 0.7;

          return (
            <React.Fragment key={index}>
              {/* Connector arrow (skip for first node) */}
              {index > 0 && (
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    ...(isHorizontal
                      ? { width: 60, height: 4 }
                      : { width: 4, height: 60 }),
                  }}
                >
                  <div
                    style={{
                      background: `linear-gradient(${
                        isHorizontal ? "to right" : "to bottom"
                      }, ${theme.primary}, ${theme.primaryLight})`,
                      borderRadius: 2,
                      ...(isHorizontal
                        ? {
                            width: `${connectorProgress * 100}%`,
                            height: "100%",
                          }
                        : {
                            width: "100%",
                            height: `${connectorProgress * 100}%`,
                          }),
                    }}
                  />
                  {/* Arrow head */}
                  {connectorProgress > 0.8 && (
                    <div
                      style={{
                        position: "absolute",
                        ...(isHorizontal
                          ? {
                              right: -6,
                              borderLeft: `10px solid ${theme.primaryLight}`,
                              borderTop: "6px solid transparent",
                              borderBottom: "6px solid transparent",
                            }
                          : {
                              bottom: -6,
                              borderTop: `10px solid ${theme.primaryLight}`,
                              borderLeft: "6px solid transparent",
                              borderRight: "6px solid transparent",
                            }),
                      }}
                    />
                  )}
                </div>
              )}

              {/* Node */}
              <div
                style={{
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "center",
                  opacity: nodeOpacity * highlightOpacity,
                  transform: `scale(${nodeScale})`,
                }}
              >
                {/* Icon circle */}
                <div
                  style={{
                    width: 80,
                    height: 80,
                    borderRadius: "50%",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontSize: 36,
                    background: isActive
                      ? `linear-gradient(135deg, ${theme.primary}, ${theme.primaryLight})`
                      : theme.surfaceElevated,
                    border: `2px solid ${
                      isActive ? theme.primary : theme.border
                    }`,
                    boxShadow: isActive
                      ? `0 0 20px ${theme.primary}40`
                      : "none",
                    transition: "all 0.3s ease",
                  }}
                >
                  {node.icon || index + 1}
                </div>

                {/* Label */}
                <div
                  style={{
                    fontFamily: theme.bodyFont,
                    fontSize: 22,
                    fontWeight: 600,
                    color: isActive ? theme.text : theme.textSecondary,
                    marginTop: 12,
                    textAlign: "center",
                    maxWidth: 140,
                  }}
                >
                  {node.label}
                </div>

                {/* Description */}
                {node.description && (
                  <div
                    style={{
                      fontFamily: theme.bodyFont,
                      fontSize: 16,
                      color: theme.textMuted,
                      marginTop: 4,
                      textAlign: "center",
                      maxWidth: 140,
                    }}
                  >
                    {node.description}
                  </div>
                )}
              </div>
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
};
```

---

## Comparison.tsx

Side-by-side A vs B comparison with slide-in animation.

```tsx
import React from "react";
import {
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  spring,
} from "remotion";
import type { Theme } from "../themes/dark";

interface ComparisonSide {
  title: string;
  items: string[];
  highlight?: boolean;
}

interface ComparisonProps {
  left: ComparisonSide;
  right: ComparisonSide;
  vsLabel?: string;
  theme: Theme;
}

export const Comparison: React.FC<ComparisonProps> = ({
  left,
  right,
  vsLabel = "VS",
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  // Left panel slides in from left
  const leftSlide = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 100, mass: 0.8 },
  });
  const leftX = interpolate(leftSlide, [0, 1], [-400, 0]);

  // Right panel slides in from right
  const rightSlide = spring({
    frame: frame - 8,
    fps,
    config: { damping: 14, stiffness: 100, mass: 0.8 },
  });
  const rightX = interpolate(rightSlide, [0, 1], [400, 0]);

  // VS label pop
  const vsScale = spring({
    frame: frame - 15,
    fps,
    config: { damping: 8, stiffness: 200, mass: 0.5 },
  });

  // Fade out
  const fadeOut = interpolate(
    frame,
    [durationInFrames - 15, durationInFrames],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  const containerOpacity = interpolate(frame, [0, 10], [0, 1], {
    extrapolateRight: "clamp",
  });

  const renderSide = (
    side: ComparisonSide,
    translateX: number,
    delayBase: number
  ) => {
    const isWinner = side.highlight === true;

    return (
      <div
        style={{
          flex: 1,
          padding: "36px 40px",
          borderRadius: 20,
          background: isWinner ? theme.surfaceElevated : theme.surface,
          border: `2px solid ${isWinner ? theme.primary : theme.border}`,
          boxShadow: isWinner
            ? `0 0 30px ${theme.primary}30`
            : theme.shadow,
          transform: `translateX(${translateX}px)`,
          display: "flex",
          flexDirection: "column",
          gap: 16,
        }}
      >
        {/* Title */}
        <div
          style={{
            fontFamily: theme.headingFont,
            fontSize: 36,
            fontWeight: 700,
            color: isWinner ? theme.primary : theme.text,
            borderBottom: `2px solid ${theme.border}`,
            paddingBottom: 12,
          }}
        >
          {side.title}
          {isWinner && (
            <span style={{ marginLeft: 12, fontSize: 28 }}>✓</span>
          )}
        </div>

        {/* Items */}
        {side.items.map((item, i) => {
          const itemDelay = delayBase + i * 8;
          const itemOpacity = interpolate(
            frame,
            [itemDelay, itemDelay + 10],
            [0, 1],
            { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
          );
          const itemTranslate = interpolate(
            frame,
            [itemDelay, itemDelay + 10],
            [15, 0],
            { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
          );

          return (
            <div
              key={i}
              style={{
                fontFamily: theme.bodyFont,
                fontSize: 24,
                color: theme.textSecondary,
                opacity: itemOpacity,
                transform: `translateY(${itemTranslate}px)`,
                paddingLeft: 20,
                borderLeft: `3px solid ${
                  isWinner ? theme.primary : theme.border
                }`,
              }}
            >
              {item}
            </div>
          );
        })}
      </div>
    );
  };

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        opacity: containerOpacity * fadeOut,
        background: "transparent",
        padding: "40px 80px",
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "stretch",
          gap: 0,
          width: "100%",
          maxWidth: 1400,
          position: "relative",
        }}
      >
        {/* Left side */}
        {renderSide(left, leftX, 20)}

        {/* VS divider */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            width: 100,
            flexShrink: 0,
            zIndex: 10,
          }}
        >
          <div
            style={{
              width: 72,
              height: 72,
              borderRadius: "50%",
              background: `linear-gradient(135deg, ${theme.primary}, ${theme.primaryLight})`,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontFamily: theme.headingFont,
              fontSize: 24,
              fontWeight: 700,
              color: "#FFFFFF",
              transform: `scale(${vsScale})`,
              boxShadow: `0 0 24px ${theme.primary}60`,
            }}
          >
            {vsLabel}
          </div>
        </div>

        {/* Right side */}
        {renderSide(right, rightX, 28)}
      </div>
    </div>
  );
};
```

---

## QuoteCard.tsx

Highlighted quote with emphasis animation on key words.

```tsx
import React from "react";
import {
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  spring,
} from "remotion";
import type { Theme } from "../themes/dark";

interface QuoteCardProps {
  quote: string;
  attribution?: string;
  emphasizeWords?: string[];
  theme: Theme;
}

export const QuoteCard: React.FC<QuoteCardProps> = ({
  quote,
  attribution,
  emphasizeWords = [],
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  // Container entrance
  const containerScale = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 80, mass: 1 },
  });

  const containerOpacity = interpolate(frame, [0, 12], [0, 1], {
    extrapolateRight: "clamp",
  });

  // Quote mark animation
  const quoteMarkScale = spring({
    frame: frame - 5,
    fps,
    config: { damping: 10, stiffness: 150, mass: 0.6 },
  });

  // Text reveal — word by word
  const words = quote.split(/\s+/);
  const wordsPerFrame = Math.max(1, Math.floor(words.length / 40));

  // Attribution fade
  const attrOpacity = interpolate(
    frame,
    [50, 65],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  // Emphasis highlight sweep
  const highlightProgress = interpolate(
    frame,
    [35, 55],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  // Fade out
  const fadeOut = interpolate(
    frame,
    [durationInFrames - 15, durationInFrames],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  // Decorative line width animation
  const lineWidth = interpolate(frame, [5, 30], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const renderQuoteText = () => {
    return words.map((word, i) => {
      const wordFrame = 10 + Math.floor(i / wordsPerFrame);
      const wordOpacity = interpolate(
        frame,
        [wordFrame, wordFrame + 3],
        [0, 1],
        { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
      );

      const isEmphasized = emphasizeWords.some(
        (ew) => word.toLowerCase().replace(/[.,!?;:]/g, "") === ew.toLowerCase()
      );

      const emphasisScale = isEmphasized
        ? interpolate(
            highlightProgress,
            [0, 0.5, 1],
            [1, 1.08, 1.04],
            { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
          )
        : 1;

      return (
        <span
          key={i}
          style={{
            opacity: wordOpacity,
            display: "inline-block",
            marginRight: "0.3em",
            transform: `scale(${emphasisScale})`,
            color: isEmphasized && highlightProgress > 0.2
              ? theme.primary
              : theme.text,
            fontWeight: isEmphasized ? 700 : 400,
            transition: "color 0.2s ease",
          }}
        >
          {word}
        </span>
      );
    });
  };

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        opacity: containerOpacity * fadeOut,
        background: "transparent",
      }}
    >
      <div
        style={{
          transform: `scale(${containerScale})`,
          maxWidth: 1100,
          padding: "56px 72px",
          borderRadius: 24,
          background: theme.surface,
          border: `1px solid ${theme.border}`,
          boxShadow: theme.shadow,
          position: "relative",
          overflow: "hidden",
        }}
      >
        {/* Decorative accent line at top */}
        <div
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            height: 4,
            width: `${lineWidth}%`,
            background: `linear-gradient(to right, ${theme.primary}, ${theme.primaryLight})`,
            borderRadius: "0 2px 2px 0",
          }}
        />

        {/* Quote mark */}
        <div
          style={{
            fontFamily: theme.headingFont,
            fontSize: 96,
            color: theme.primary,
            opacity: 0.3,
            lineHeight: 0.8,
            transform: `scale(${quoteMarkScale})`,
            marginBottom: -20,
          }}
        >
          &ldquo;
        </div>

        {/* Quote text */}
        <div
          style={{
            fontFamily: theme.headingFont,
            fontSize: 42,
            lineHeight: 1.4,
            color: theme.text,
            letterSpacing: "-0.01em",
          }}
        >
          {renderQuoteText()}
        </div>

        {/* Attribution */}
        {attribution && (
          <div
            style={{
              fontFamily: theme.bodyFont,
              fontSize: 22,
              color: theme.textMuted,
              marginTop: 28,
              opacity: attrOpacity,
              paddingLeft: 20,
              borderLeft: `3px solid ${theme.primary}`,
            }}
          >
            — {attribution}
          </div>
        )}
      </div>
    </div>
  );
};
```

---

## BulletList.tsx

Animated bullet list with staggered reveals.

```tsx
import React from "react";
import {
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  spring,
} from "remotion";
import type { Theme } from "../themes/dark";

interface BulletListProps {
  title?: string;
  items: string[];
  ordered?: boolean;
  theme: Theme;
}

export const BulletList: React.FC<BulletListProps> = ({
  title,
  items,
  ordered = false,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  // Container entrance
  const containerOpacity = interpolate(frame, [0, 12], [0, 1], {
    extrapolateRight: "clamp",
  });

  const containerScale = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 80, mass: 1 },
  });

  // Title
  const titleOpacity = interpolate(frame, [5, 18], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const titleTranslateY = interpolate(frame, [5, 18], [-15, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Stagger each item by 12 frames
  const itemStagger = 12;
  const itemStartFrame = title ? 22 : 12;

  // Fade out
  const fadeOut = interpolate(
    frame,
    [durationInFrames - 15, durationInFrames],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        opacity: containerOpacity * fadeOut,
        background: "transparent",
      }}
    >
      <div
        style={{
          transform: `scale(${containerScale})`,
          maxWidth: 900,
          padding: "48px 64px",
          borderRadius: 24,
          background: theme.surface,
          border: `1px solid ${theme.border}`,
          boxShadow: theme.shadow,
        }}
      >
        {/* Title */}
        {title && (
          <div
            style={{
              fontFamily: theme.headingFont,
              fontSize: 40,
              fontWeight: 700,
              color: theme.text,
              marginBottom: 32,
              opacity: titleOpacity,
              transform: `translateY(${titleTranslateY}px)`,
              borderBottom: `2px solid ${theme.border}`,
              paddingBottom: 16,
            }}
          >
            {title}
          </div>
        )}

        {/* Items */}
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {items.map((item, i) => {
            const startFrame = itemStartFrame + i * itemStagger;

            // Slide in from left
            const slideX = interpolate(
              frame,
              [startFrame, startFrame + 10],
              [-30, 0],
              { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
            );

            const itemOpacity = interpolate(
              frame,
              [startFrame, startFrame + 10],
              [0, 1],
              { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
            );

            // Bullet/number scale pop
            const bulletScale = spring({
              frame: frame - startFrame,
              fps,
              config: { damping: 8, stiffness: 200, mass: 0.4 },
            });

            // Active highlight — the most recently revealed item glows
            const isLatest =
              frame >= startFrame &&
              (i === items.length - 1 ||
                frame < itemStartFrame + (i + 1) * itemStagger + 10);

            return (
              <div
                key={i}
                style={{
                  display: "flex",
                  alignItems: "flex-start",
                  gap: 20,
                  opacity: itemOpacity,
                  transform: `translateX(${slideX}px)`,
                }}
              >
                {/* Bullet / Number */}
                <div
                  style={{
                    flexShrink: 0,
                    width: 44,
                    height: 44,
                    borderRadius: ordered ? 12 : "50%",
                    background: isLatest
                      ? `linear-gradient(135deg, ${theme.primary}, ${theme.primaryLight})`
                      : theme.surfaceElevated,
                    border: `2px solid ${
                      isLatest ? theme.primary : theme.border
                    }`,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontFamily: theme.bodyFont,
                    fontSize: ordered ? 22 : 14,
                    fontWeight: 700,
                    color: isLatest ? "#FFFFFF" : theme.textSecondary,
                    transform: `scale(${bulletScale})`,
                    boxShadow: isLatest
                      ? `0 0 16px ${theme.primary}40`
                      : "none",
                  }}
                >
                  {ordered ? i + 1 : "●"}
                </div>

                {/* Text */}
                <div
                  style={{
                    fontFamily: theme.bodyFont,
                    fontSize: 28,
                    color: isLatest ? theme.text : theme.textSecondary,
                    lineHeight: 1.5,
                    paddingTop: 6,
                  }}
                >
                  {item}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
```

---

## SubtitleTrack.tsx

Full-video subtitle overlay with keyword highlighting (bold + primary color on key words).

```tsx
import React from "react";
import {
  useCurrentFrame,
  useVideoConfig,
  interpolate,
} from "remotion";
import type { Theme } from "../themes/dark";

interface SubtitleWord {
  word: string;
  start: number;
  end: number;
}

interface SubtitleSegment {
  start: number;
  end: number;
  text: string;
  words?: SubtitleWord[];
}

interface SubtitleTrackProps {
  segments: SubtitleSegment[];
  keywords?: string[];
  maxLines?: number;
  position?: "bottom" | "top";
  theme: Theme;
}

export const SubtitleTrack: React.FC<SubtitleTrackProps> = ({
  segments,
  keywords = [],
  maxLines = 2,
  position = "bottom",
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const currentTimeS = frame / fps;

  // Find the active segment(s) at current time
  const activeSegments = segments.filter(
    (seg) => currentTimeS >= seg.start && currentTimeS <= seg.end
  );

  if (activeSegments.length === 0) {
    return null;
  }

  // Take up to maxLines segments
  const displaySegments = activeSegments.slice(0, maxLines);

  // Normalize keyword list for matching
  const keywordSet = new Set(
    keywords.map((k) => k.toLowerCase().replace(/[.,!?;:]/g, ""))
  );

  const renderSegment = (segment: SubtitleSegment, segIndex: number) => {
    // If word-level timestamps exist, render word-by-word with active highlighting
    if (segment.words && segment.words.length > 0) {
      return (
        <div
          key={segIndex}
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "center",
            gap: "0 0.3em",
          }}
        >
          {segment.words.map((wordObj, wi) => {
            const isActive =
              currentTimeS >= wordObj.start && currentTimeS <= wordObj.end;
            const isPast = currentTimeS > wordObj.end;
            const cleanWord = wordObj.word
              .toLowerCase()
              .replace(/[.,!?;:]/g, "");
            const isKeyword = keywordSet.has(cleanWord);

            // Pop scale for the currently spoken word
            const wordScale = isActive ? 1.08 : 1;

            // Determine color
            let wordColor = theme.textSecondary;
            if (isActive) {
              wordColor = theme.text;
            } else if (isPast) {
              wordColor = theme.text;
            }
            if (isKeyword && (isActive || isPast)) {
              wordColor = theme.primary;
            }

            return (
              <span
                key={wi}
                style={{
                  display: "inline-block",
                  fontFamily: theme.bodyFont,
                  fontSize: 48,
                  fontWeight: isKeyword ? 800 : isActive ? 700 : 500,
                  color: wordColor,
                  transform: `scale(${wordScale})`,
                  transition: "transform 0.1s ease, color 0.1s ease",
                  textShadow: isActive
                    ? `0 2px 8px rgba(0,0,0,0.6)`
                    : "0 2px 4px rgba(0,0,0,0.4)",
                }}
              >
                {wordObj.word}
              </span>
            );
          })}
        </div>
      );
    }

    // Fallback: render full text with keyword highlighting
    const words = segment.text.split(/\s+/);
    return (
      <div
        key={segIndex}
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: "0 0.3em",
        }}
      >
        {words.map((word, wi) => {
          const cleanWord = word.toLowerCase().replace(/[.,!?;:]/g, "");
          const isKeyword = keywordSet.has(cleanWord);

          return (
            <span
              key={wi}
              style={{
                display: "inline-block",
                fontFamily: theme.bodyFont,
                fontSize: 48,
                fontWeight: isKeyword ? 800 : 500,
                color: isKeyword ? theme.primary : theme.text,
                textShadow: "0 2px 4px rgba(0,0,0,0.4)",
              }}
            >
              {word}
            </span>
          );
        })}
      </div>
    );
  };

  // Container fade based on segment timing
  const firstSeg = displaySegments[0];
  const segOpacity = interpolate(
    currentTimeS,
    [firstSeg.start, firstSeg.start + 0.15, firstSeg.end - 0.15, firstSeg.end],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        ...(position === "bottom"
          ? { bottom: 80 }
          : { top: 80 }),
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 8,
        padding: "0 120px",
        opacity: segOpacity,
      }}
    >
      {/* Background pill */}
      <div
        style={{
          background: "rgba(0, 0, 0, 0.65)",
          borderRadius: 16,
          padding: "16px 36px",
          backdropFilter: "blur(8px)",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 6,
          maxWidth: "85%",
        }}
      >
        {displaySegments.map((seg, i) => renderSegment(seg, i))}
      </div>
    </div>
  );
};
```
