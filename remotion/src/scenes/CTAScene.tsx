import React from "react";
import { interpolate, spring, useCurrentFrame } from "remotion";
import type { ThemeConfig } from "../theme";
import type { CTAContent } from "../types";

interface Props {
  content: CTAContent;
  theme: ThemeConfig;
  fps: number;
}

export const CTAScene: React.FC<Props> = ({ content, theme, fps }) => {
  const frame = useCurrentFrame();

  // Headline drops from above
  const headlineSpring = spring({
    frame: Math.max(0, frame - 4),
    fps,
    config: { damping: 22, stiffness: 140 },
  });
  const headlineY = interpolate(headlineSpring, [0, 1], [-55, 0]);
  const headlineOpacity = interpolate(headlineSpring, [0, 0.25], [0, 1]);

  // Subheadline fades slightly after
  const subOpacity = interpolate(frame, [22, 36], [0, 1], {
    extrapolateRight: "clamp",
  });

  // CTA URL fades in last
  const ctaOpacity = interpolate(frame, [55, 70], [0, 1], {
    extrapolateRight: "clamp",
  });

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        padding: "112px 28px 155px",
        display: "flex",
        flexDirection: "column",
      }}
    >
      {/* Main headline */}
      <div
        style={{
          fontSize: content.headline.length > 14 ? 46 : 68,
          fontWeight: 900,
          color: theme.brand.text,
          fontFamily: "system-ui, sans-serif",
          lineHeight: 1.05,
          transform: `translateY(${headlineY}px)`,
          opacity: headlineOpacity,
        }}
      >
        {content.headline}
      </div>

      {/* Subheadline */}
      {content.subheadline && (
        <div
          style={{
            fontSize: 20,
            fontWeight: 400,
            color: theme.brand.textMuted,
            fontFamily: "system-ui, sans-serif",
            marginTop: 8,
            marginBottom: 4,
            opacity: subOpacity,
          }}
        >
          {content.subheadline}
        </div>
      )}

      {/* Bullet points */}
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: 12,
          marginTop: 24,
          flex: 1,
        }}
      >
        {content.bullets.map((bullet, i) => {
          const delay = 28 + i * 14;
          const bulletSpring = spring({
            frame: Math.max(0, frame - delay),
            fps,
            config: { damping: 22, stiffness: 130 },
          });
          const bulletX = interpolate(bulletSpring, [0, 1], [-44, 0]);
          const bulletOpacity = interpolate(bulletSpring, [0, 0.35], [0, 1]);

          return (
            <div
              key={i}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 14,
                transform: `translateX(${bulletX}px)`,
                opacity: bulletOpacity,
                background: theme.card.background,
                borderRadius: 14,
                padding: "13px 18px",
                boxShadow: theme.card.shadow,
                border: `1px solid ${theme.card.border}`,
                backdropFilter: "blur(8px)",
                WebkitBackdropFilter: "blur(8px)",
              }}
            >
              <div
                style={{
                  width: 34,
                  height: 34,
                  background: `linear-gradient(135deg, ${theme.brand.primary}, ${theme.brand.secondary})`,
                  borderRadius: "50%",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 16,
                  color: "white",
                  fontWeight: 700,
                  flexShrink: 0,
                  fontFamily: "system-ui, sans-serif",
                }}
              >
                ✓
              </div>
              <span
                style={{
                  fontSize: 17,
                  fontWeight: 600,
                  color: theme.brand.text,
                  fontFamily: "system-ui, sans-serif",
                }}
              >
                {bullet}
              </span>
            </div>
          );
        })}
      </div>

      {/* CTA URL */}
      {content.ctaText && (
        <div
          style={{
            marginTop: 18,
            fontSize: 15,
            fontWeight: 700,
            color: theme.brand.primary,
            fontFamily: "system-ui, sans-serif",
            textDecoration: "underline",
            textDecorationThickness: 2,
            letterSpacing: 0.3,
            opacity: ctaOpacity,
          }}
        >
          {content.ctaText}
        </div>
      )}
    </div>
  );
};
