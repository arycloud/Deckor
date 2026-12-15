import React from "react";
import { interpolate, spring, useCurrentFrame } from "remotion";
import type { ThemeConfig } from "../theme";

interface Props {
  icon?: string;
  title: string;
  subtitle?: string;
  theme: ThemeConfig;
  fps: number;
  delay?: number;  // frame offset before sliding in
}

export const BottomCard: React.FC<Props> = ({
  icon,
  title,
  subtitle,
  theme,
  fps,
  delay = 35,
}) => {
  const frame = useCurrentFrame();

  const progress = spring({
    frame: Math.max(0, frame - delay),
    fps,
    config: { damping: 22, stiffness: 120 },
  });

  const translateY = interpolate(progress, [0, 1], [90, 0]);
  const opacity = interpolate(progress, [0, 0.25], [0, 1]);

  return (
    <div
      style={{
        position: "absolute",
        bottom: 66,
        left: 22,
        right: 22,
        transform: `translateY(${translateY}px)`,
        opacity,
        background: theme.card.background,
        borderRadius: 18,
        padding: "14px 18px",
        display: "flex",
        alignItems: "center",
        gap: 14,
        boxShadow: theme.card.shadow,
        border: `1px solid ${theme.card.border}`,
        backdropFilter: "blur(10px)",
        WebkitBackdropFilter: "blur(10px)",
        zIndex: 10,
      }}
    >
      {icon && (
        <div
          style={{
            width: 48,
            height: 48,
            background: `linear-gradient(135deg, ${theme.brand.primary}, ${theme.brand.secondary})`,
            borderRadius: 13,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 22,
            flexShrink: 0,
          }}
        >
          {icon}
        </div>
      )}
      <div style={{ minWidth: 0 }}>
        <div
          style={{
            fontSize: 17,
            fontWeight: 700,
            color: theme.brand.text,
            fontFamily: "system-ui, sans-serif",
            lineHeight: 1.25,
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
          }}
        >
          {title}
        </div>
        {subtitle && (
          <div
            style={{
              fontSize: 13,
              color: theme.brand.textMuted,
              marginTop: 3,
              fontFamily: "system-ui, sans-serif",
              whiteSpace: "nowrap",
              overflow: "hidden",
              textOverflow: "ellipsis",
            }}
          >
            {subtitle}
          </div>
        )}
      </div>
    </div>
  );
};
