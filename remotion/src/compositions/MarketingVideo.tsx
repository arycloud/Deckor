import React from "react";
import { AbsoluteFill, Audio, Series, staticFile } from "remotion";
import { Background } from "../components/Background";
import { BottomCard } from "../components/BottomCard";
import { BrandOverlay } from "../components/BrandOverlay";
import { Waveform } from "../components/Waveform";
import { CTAScene } from "../scenes/CTAScene";
import { FeatureScene } from "../scenes/FeatureScene";
import { ListScene } from "../scenes/ListScene";
import { StatScene } from "../scenes/StatScene";
import { themes } from "../theme";
import type {
  CTAContent,
  FeatureContent,
  ListContent,
  StatContent,
  VideoConfig,
} from "../types";

export const MarketingVideo: React.FC<VideoConfig> = (config) => {
  const theme = themes[config.theme] ?? themes["light_blue"];
  const { width, height, fps, scenes } = config;
  const totalScenes = scenes.length;

  return (
    <AbsoluteFill>
      <Series>
        {scenes.map((scene, idx) => (
          <Series.Sequence
            key={scene.id}
            durationInFrames={scene.durationInFrames}
            layout="none"
          >
            <AbsoluteFill>
              {/* Layer 0: background */}
              <Background theme={theme} width={width} height={height} />

              {/* Layer 1: scene content */}
              {scene.type === "stat" && (
                <StatScene
                  content={scene.content as StatContent}
                  theme={theme}
                  fps={fps}
                  durationInFrames={scene.durationInFrames}
                />
              )}
              {scene.type === "list" && (
                <ListScene
                  content={scene.content as ListContent}
                  theme={theme}
                  fps={fps}
                />
              )}
              {scene.type === "feature" && (
                <FeatureScene
                  content={scene.content as FeatureContent}
                  theme={theme}
                  fps={fps}
                />
              )}
              {scene.type === "cta" && (
                <CTAScene
                  content={scene.content as CTAContent}
                  theme={theme}
                  fps={fps}
                />
              )}

              {/* Layer 2: brand overlay — logo, tag, progress bar (always on top of content) */}
              <BrandOverlay
                theme={theme}
                sectionTag={scene.sectionTag}
                currentScene={idx + 1}
                totalScenes={totalScenes}
                width={width}
                fps={fps}
                logoFile={config.brand === "alnafi_academy" ? "logo_academy.png" : "logo.png"}
              />

              {/* Layer 3: bottom card */}
              <BottomCard
                icon={scene.bottomCard.icon}
                title={scene.bottomCard.title}
                subtitle={scene.bottomCard.subtitle}
                theme={theme}
                fps={fps}
                delay={38}
              />

              {/* Layer 4: waveform */}
              <Waveform width={width} color={theme.waveform} />

              {/* Audio track for this scene */}
              {scene.audioFile && (
                <Audio src={staticFile(`audio/${scene.audioFile}`)} />
              )}
            </AbsoluteFill>
          </Series.Sequence>
        ))}
      </Series>
    </AbsoluteFill>
  );
};
