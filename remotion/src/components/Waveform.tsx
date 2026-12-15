import React from "react";
import { useCurrentFrame } from "remotion";

interface Props {
  width: number;
  color: string;
  height?: number;
}

// Two overlapping sine waves animate to simulate a live audio waveform
export const Waveform: React.FC<Props> = ({ width, color, height = 56 }) => {
  const frame = useCurrentFrame();
  const pts = width / 2;   // number of sample points

  const buildPath = (phase: number, amp: number, freq: number): string => {
    const points: string[] = [];
    for (let i = 0; i <= pts; i++) {
      const x = (i / pts) * width;
      const envelope = Math.sin((i / pts) * Math.PI); // louder in the middle
      const y =
        height / 2 +
        Math.sin(i * freq + frame * 0.09 + phase) * amp * envelope * 0.65 +
        Math.sin(i * freq * 1.6 + frame * 0.06 + phase + 1.1) * amp * envelope * 0.35;
      points.push(i === 0 ? `M ${x} ${y}` : `L ${x} ${y}`);
    }
    return points.join(" ");
  };

  return (
    <div
      style={{
        position: "absolute",
        bottom: 0,
        left: 0,
        right: 0,
        height,
        pointerEvents: "none",
      }}
    >
      <svg width={width} height={height}>
        <path
          d={buildPath(0, 18, 0.18)}
          fill="none"
          stroke={color}
          strokeWidth="1.8"
          strokeLinecap="round"
          opacity={0.65}
        />
        <path
          d={buildPath(Math.PI * 0.7, 10, 0.24)}
          fill="none"
          stroke={color}
          strokeWidth="1.2"
          strokeLinecap="round"
          opacity={0.35}
        />
      </svg>
    </div>
  );
};
