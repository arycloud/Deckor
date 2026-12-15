import React from "react";
import { interpolate, spring, useCurrentFrame } from "remotion";
import type { ThemeConfig } from "../theme";
import type { FeatureContent } from "../types";

interface Props {
  content: FeatureContent;
  theme: ThemeConfig;
  fps: number;
}

export const FeatureScene: React.FC<Props> = ({ content, theme, fps }) => {
  const frame = useCurrentFrame();

  // Pills fade + drop from top
  const pillOpacity = interpolate(frame, [6, 24], [0, 1], {
    extrapolateRight: "clamp",
  });
  const pillY = interpolate(frame, [6, 24], [-18, 0], {
    extrapolateRight: "clamp",
  });

  // Central icon scales in with spring
  const iconSpring = spring({
    frame: Math.max(0, frame - 18),
    fps,
    config: { damping: 18, stiffness: 130 },
  });
  const iconScale = interpolate(iconSpring, [0, 1], [0.1, 1]);

  // Gentle pulse on the icon box
  const pulse = 1 + Math.sin(frame * 0.07) * 0.025;

  // Headline slides up after icon
  const headlineSpring = spring({
    frame: Math.max(0, frame - 38),
    fps,
    config: { damping: 22, stiffness: 130 },
  });
  const headlineY = interpolate(headlineSpring, [0, 1], [28, 0]);
  const headlineOpacity = interpolate(headlineSpring, [0, 0.35], [0, 1]);

  // Subtext after headline
  const subtextOpacity = interpolate(frame, [55, 70], [0, 1], {
    extrapolateRight: "clamp",
  });

  return (
    <div style={{ position: "absolute", inset: 0 }}>
      {/* Feature pills at top */}
      <div
        style={{
          position: "absolute",
          top: 106,
          left: 20,
          right: 20,
          display: "flex",
          justifyContent: "center",
          flexWrap: "wrap",
          gap: 8,
          opacity: pillOpacity,
          transform: `translateY(${pillY}px)`,
        }}
      >
        {content.pills.map((pill, i) => (
          <div
            key={i}
            style={{
              background: i === 0 ? theme.brand.primary : theme.tag.background,
              border: `1.5px solid ${theme.brand.primary}`,
              borderRadius: 22,
              padding: "7px 16px",
              fontSize: 13,
              fontWeight: 600,
              color: i === 0 ? "white" : theme.tag.text,
              fontFamily: "system-ui, sans-serif",
              backdropFilter: "blur(8px)",
              WebkitBackdropFilter: "blur(8px)",
            }}
          >
            {pill}
          </div>
        ))}
      </div>

      {/* Central icon block */}
      <div
        style={{
          position: "absolute",
          top: "32%",
          left: "50%",
          transform: `translate(-50%, -50%) scale(${iconScale * pulse})`,
        }}
      >
        <div
          style={{
            width: 128,
            height: 128,
            background: `linear-gradient(135deg, ${theme.brand.primary} 0%, ${theme.brand.secondary} 100%)`,
            borderRadius: 32,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 60,
            boxShadow: `0 20px 60px ${theme.brand.primary}50`,
          }}
        >
          {content.icon}
        </div>
      </div>

      {/* Headline below icon */}
      <div
        style={{
          position: "absolute",
          top: "54%",
          left: 24,
          right: 24,
          textAlign: "center",
          transform: `translateY(${headlineY}px)`,
          opacity: headlineOpacity,
        }}
      >
        <div
          style={{
            fontSize: content.headline.length > 18 ? 28 : 36,
            fontWeight: 800,
            color: theme.brand.text,
            fontFamily: "system-ui, sans-serif",
            lineHeight: 1.2,
          }}
        >
          {content.headline}
        </div>

        {content.subtext && (
          <div
            style={{
              fontSize: 16,
              color: theme.brand.textMuted,
              fontFamily: "system-ui, sans-serif",
              marginTop: 10,
              opacity: subtextOpacity,
            }}
          >
            {content.subtext}
          </div>
        )}
      </div>
    </div>
  );
};
