import React from "react";
import { useCurrentFrame } from "remotion";
import type { ThemeConfig } from "../theme";

const NUM_RAYS = 28;

// Deterministic particle positions (avoids random re-renders)
const PARTICLES = Array.from({ length: 22 }, (_, i) => ({
  x: ((i * 41 + 17) % 97) + 1.5,
  y: ((i * 67 + 11) % 94) + 3,
  r: 2 + (i % 4),
  speed: 0.028 + (i % 6) * 0.008,
  phase: i * 1.31,
}));

interface Props {
  theme: ThemeConfig;
  width: number;
  height: number;
}

export const Background: React.FC<Props> = ({ theme, width, height }) => {
  const frame = useCurrentFrame();
  const rayRotation = frame * 0.035; // very slow rotation
  const cx = width * 0.5;
  const cy = height * 0.36;
  const rayLen = Math.max(width, height) * 1.4;

  const gradStops = theme.background.gradients;

  return (
    <div
      style={{
        position: "absolute",
        width,
        height,
        background: `linear-gradient(180deg, ${gradStops[0]} 0%, ${gradStops[1]} 50%, ${gradStops[2]} 100%)`,
        overflow: "hidden",
      }}
    >
      <svg
        width={width}
        height={height}
        style={{ position: "absolute", top: 0, left: 0 }}
      >
        <defs>
          <radialGradient id="bgGlow" cx="50%" cy="36%" r="55%">
            <stop offset="0%" stopColor={gradStops[1]} stopOpacity="0.6" />
            <stop offset="100%" stopColor={gradStops[0]} stopOpacity="0" />
          </radialGradient>
        </defs>

        {/* Soft glow at center */}
        <ellipse cx={cx} cy={cy} rx={width * 0.6} ry={height * 0.4} fill="url(#bgGlow)" />

        {/* Sunburst rays */}
        {Array.from({ length: NUM_RAYS }, (_, i) => {
          const angle = ((i * 360) / NUM_RAYS + rayRotation) * (Math.PI / 180);
          return (
            <line
              key={i}
              x1={cx}
              y1={cy}
              x2={cx + rayLen * Math.cos(angle)}
              y2={cy + rayLen * Math.sin(angle)}
              stroke={theme.background.rayColor}
              strokeWidth="1.8"
            />
          );
        })}

        {/* Floating particles */}
        {PARTICLES.map((p, i) => {
          const bobY = Math.sin(frame * p.speed + p.phase) * 9;
          const bobX = Math.cos(frame * p.speed * 0.6 + p.phase) * 4;
          return (
            <circle
              key={i}
              cx={`${p.x}%`}
              cy={`${p.y}%`}
              r={p.r}
              fill={theme.background.particleColor}
              transform={`translate(${bobX}, ${bobY})`}
            />
          );
        })}
      </svg>
    </div>
  );
};
