import React from "react";
import { interpolate, spring, useCurrentFrame } from "remotion";
import type { ThemeConfig } from "../theme";
import type { StatContent } from "../types";

interface Props {
  content: StatContent;
  theme: ThemeConfig;
  fps: number;
  durationInFrames: number;
}

export const StatScene: React.FC<Props> = ({ content, theme, fps }) => {
  const frame = useCurrentFrame();

  // Context pills — fade + slide down from top
  const pillProgress = interpolate(frame, [8, 28], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Main value counter — spring count-up starting at frame 18
  const countSpring = spring({
    frame: Math.max(0, frame - 18),
    fps,
    config: { damping: 60, mass: 1.8, stiffness: 40 },
  });
  const displayValue = Math.round(
    interpolate(countSpring, [0, 1], [0, content.value])
  );

  // Value block scale-in
  const valueSpring = spring({
    frame: Math.max(0, frame - 14),
    fps,
    config: { damping: 22, stiffness: 120 },
  });
  const valueScale = interpolate(valueSpring, [0, 1], [0.6, 1]);
  const valueOpacity = interpolate(valueSpring, [0, 0.3], [0, 1]);

  // Label / context fade in slightly after
  const labelOpacity = interpolate(frame, [35, 50], [0, 1], {
    extrapolateRight: "clamp",
  });

  return (
    <div style={{ position: "absolute", inset: 0 }}>
      {/* Context pills */}
      {content.pills && content.pills.length > 0 && (
        <div
          style={{
            position: "absolute",
            top: 108,
            left: 24,
            right: 24,
            display: "flex",
            gap: 10,
            justifyContent: "center",
            flexWrap: "wrap",
            opacity: pillProgress,
            transform: `translateY(${interpolate(pillProgress, [0, 1], [-16, 0])}px)`,
          }}
        >
          {content.pills.map((pill, i) => (
            <div
              key={i}
              style={{
                background: "rgba(255,255,255,0.88)",
                border: `1.5px solid ${theme.brand.primary}`,
                borderRadius: 22,
                padding: "7px 16px",
                fontSize: 14,
                fontWeight: 600,
                color: theme.brand.primary,
                fontFamily: "system-ui, sans-serif",
              }}
            >
              {pill}
            </div>
          ))}
        </div>
      )}

      {/* Central metric block */}
      <div
        style={{
          position: "absolute",
          top: "30%",
          left: "50%",
          transform: `translate(-50%, -50%) scale(${valueScale})`,
          opacity: valueOpacity,
          textAlign: "center",
          width: "90%",
        }}
      >
        {/* Prefix */}
        {content.prefix && (
          <div
            style={{
              fontSize: 26,
              fontWeight: 600,
              color: theme.brand.primary,
              fontFamily: "system-ui, sans-serif",
              marginBottom: 2,
              letterSpacing: 1,
            }}
          >
            {content.prefix}
          </div>
        )}

        {/* Big animated number */}
        <div
          style={{
            fontSize: 96,
            fontWeight: 900,
            color: theme.statValue,
            fontFamily: "system-ui, sans-serif",
            lineHeight: 1,
            letterSpacing: -3,
          }}
        >
          {displayValue.toLocaleString()}
        </div>

        {/* Suffix */}
        {content.suffix && (
          <div
            style={{
              fontSize: 20,
              fontWeight: 500,
              color: theme.brand.primary,
              fontFamily: "system-ui, sans-serif",
              marginTop: 4,
            }}
          >
            {content.suffix}
          </div>
        )}

        {/* Label */}
        <div
          style={{
            fontSize: 22,
            fontWeight: 400,
            color: theme.brand.text,
            fontFamily: "system-ui, sans-serif",
            marginTop: 8,
            opacity: labelOpacity,
          }}
        >
          {content.label}
        </div>

        {/* Context */}
        {content.context && (
          <div
            style={{
              fontSize: 15,
              color: theme.brand.textMuted,
              fontFamily: "system-ui, sans-serif",
              marginTop: 10,
              opacity: labelOpacity,
            }}
          >
            {content.context}
          </div>
        )}
      </div>
    </div>
  );
};
