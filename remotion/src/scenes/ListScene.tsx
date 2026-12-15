import React from "react";
import { interpolate, spring, useCurrentFrame } from "remotion";
import type { ThemeConfig } from "../theme";
import type { ListContent } from "../types";

interface Props {
  content: ListContent;
  theme: ThemeConfig;
  fps: number;
}

const ITEM_STAGGER = 14;
const HEADLINE_DELAY = 8;
const ITEMS_START = 28;

export const ListScene: React.FC<Props> = ({ content, theme, fps }) => {
  const frame = useCurrentFrame();
  const isGrid = content.items.length > 3;

  const headlineSpring = spring({
    frame: Math.max(0, frame - HEADLINE_DELAY),
    fps,
    config: { damping: 22, stiffness: 130 },
  });
  const headlineY = interpolate(headlineSpring, [0, 1], [-28, 0]);
  const headlineOpacity = interpolate(headlineSpring, [0, 0.35], [0, 1]);

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        padding: "108px 24px 148px",
        display: "flex",
        flexDirection: "column",
      }}
    >
      {/* Section headline */}
      <div
        style={{
          fontSize: content.headline.length > 20 ? 30 : 36,
          fontWeight: 800,
          color: theme.brand.text,
          fontFamily: "system-ui, sans-serif",
          lineHeight: 1.2,
          marginBottom: 18,
          transform: `translateY(${headlineY}px)`,
          opacity: headlineOpacity,
        }}
      >
        {content.headline}
      </div>

      {/* Items */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: isGrid ? "1fr 1fr" : "1fr",
          gap: isGrid ? 10 : 12,
          flex: 1,
          alignContent: "start",
        }}
      >
        {content.items.map((item, i) => {
          const delay = ITEMS_START + i * ITEM_STAGGER;
          const itemSpring = spring({
            frame: Math.max(0, frame - delay),
            fps,
            config: { damping: 22, stiffness: 130 },
          });
          const itemY = interpolate(itemSpring, [0, 1], [36, 0]);
          const itemOpacity = interpolate(itemSpring, [0, 0.35], [0, 1]);

          return (
            <div
              key={i}
              style={{
                background: theme.card.background,
                border: `1px solid ${theme.card.border}`,
                borderRadius: 16,
                padding: isGrid ? "12px 14px" : "14px 18px",
                boxShadow: theme.card.shadow,
                transform: `translateY(${itemY}px)`,
                opacity: itemOpacity,
                backdropFilter: "blur(6px)",
                WebkitBackdropFilter: "blur(6px)",
              }}
            >
              {/* Number badge */}
              <div
                style={{
                  fontSize: 10,
                  fontWeight: 700,
                  color: theme.brand.primary,
                  marginBottom: 5,
                  fontFamily: "system-ui, sans-serif",
                  letterSpacing: 0.5,
                }}
              >
                {String(i + 1).padStart(2, "0")}
              </div>

              {/* Icon + title row */}
              <div
                style={{
                  display: "flex",
                  alignItems: "flex-start",
                  gap: 8,
                }}
              >
                {item.icon && (
                  <span style={{ fontSize: isGrid ? 18 : 20, lineHeight: 1.3 }}>
                    {item.icon}
                  </span>
                )}
                <div>
                  <div
                    style={{
                      fontSize: isGrid ? 16 : 20,
                      fontWeight: 700,
                      color: theme.brand.text,
                      fontFamily: "system-ui, sans-serif",
                      lineHeight: 1.25,
                    }}
                  >
                    {item.title}
                  </div>
                  {item.subtitle && (
                    <div
                      style={{
                        fontSize: isGrid ? 11 : 13,
                        color: theme.brand.textMuted,
                        marginTop: 3,
                        fontFamily: "system-ui, sans-serif",
                        lineHeight: 1.3,
                      }}
                    >
                      {item.subtitle}
                    </div>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
