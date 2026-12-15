import React from "react";
import { interpolate, spring, staticFile, useCurrentFrame } from "remotion";
import type { ThemeConfig } from "../theme";

interface Props {
  theme: ThemeConfig;
  sectionTag: string;
  currentScene: number;
  totalScenes: number;
  width: number;
  fps: number;
  logoFile?: string;  // filename in public/ — if omitted, text logo is rendered
}

export const BrandOverlay: React.FC<Props> = ({
  theme,
  sectionTag,
  currentScene,
  totalScenes,
  width,
  fps,
  logoFile,
}) => {
  const frame = useCurrentFrame();

  // Logo fades in
  const logoOpacity = interpolate(frame, [0, 12], [0, 1], {
    extrapolateRight: "clamp",
  });

  // Section tag slides in from right
  const tagProgress = spring({ frame: Math.max(0, frame - 3), fps, config: { damping: 22, stiffness: 140 } });
  const tagX = interpolate(tagProgress, [0, 1], [100, 0]);
  const tagOpacity = interpolate(tagProgress, [0, 0.4], [0, 1]);

  // Progress bar fills from previous scene boundary
  const prevFraction = (currentScene - 1) / totalScenes;
  const curFraction = currentScene / totalScenes;
  const barProgress = spring({ frame, fps, config: { damping: 28, stiffness: 80 } });
  const barFrac = interpolate(barProgress, [0, 1], [prevFraction, curFraction]);
  const barWidth = barFrac * (width - 80);

  return (
    <>
      {/* Logo — top left */}
      <div
        style={{
          position: "absolute",
          top: 28,
          left: 28,
          opacity: logoOpacity,
          zIndex: 20,
        }}
      >
        {logoFile ? (
          <img
            src={staticFile(logoFile)}
            style={{ height: 46, objectFit: "contain" }}
            alt="Al Nafi"
          />
        ) : (
          // Text placeholder — swap for <img> once logo asset is provided
          <div
            style={{
              background: "white",
              borderRadius: 10,
              padding: "6px 14px",
              display: "flex",
              alignItems: "center",
              gap: 6,
              boxShadow: "0 2px 10px rgba(0,0,0,0.13)",
            }}
          >
            <span
              style={{
                fontWeight: 800,
                fontSize: 17,
                color: "#1B72D4",
                fontFamily: "system-ui, sans-serif",
                letterSpacing: -0.5,
              }}
            >
              al-nafi
            </span>
            <span
              style={{
                fontWeight: 400,
                fontSize: 9,
                color: "#555",
                fontFamily: "system-ui, sans-serif",
                lineHeight: 1.3,
              }}
            >
              INTERNATIONAL
              <br />
              COLLEGE
            </span>
          </div>
        )}
      </div>

      {/* Section tag — top right */}
      <div
        style={{
          position: "absolute",
          top: 28,
          right: 28,
          zIndex: 20,
          transform: `translateX(${tagX}px)`,
          opacity: tagOpacity,
          background: theme.tag.background,
          border: `1.5px solid ${theme.tag.border}`,
          borderRadius: 22,
          padding: "7px 18px",
          fontSize: 12,
          fontWeight: 700,
          letterSpacing: 1.6,
          color: theme.tag.text,
          fontFamily: "system-ui, sans-serif",
          backdropFilter: "blur(8px)",
          WebkitBackdropFilter: "blur(8px)",
        }}
      >
        {sectionTag}
      </div>

      {/* Progress bar — just below logo/tag row */}
      <div
        style={{
          position: "absolute",
          top: 92,
          left: 40,
          right: 40,
          height: 3,
          background: "rgba(27,114,212,0.14)",
          borderRadius: 2,
          zIndex: 20,
          overflow: "hidden",
        }}
      >
        <div
          style={{
            width: barWidth,
            height: "100%",
            background: theme.progressBar,
            borderRadius: 2,
            transition: "width 0.4s ease",
          }}
        />
      </div>
    </>
  );
};
