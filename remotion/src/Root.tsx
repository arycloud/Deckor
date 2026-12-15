import React from "react";
import { Composition } from "remotion";
import { MarketingVideo } from "./compositions/MarketingVideo";
import type { VideoConfig } from "./types";

// Default props — used in Remotion Studio preview and as schema baseline.
// Actual videos pass --props from the Python renderer.
const PREVIEW_CONFIG: VideoConfig = {
  id: "usmle_cdt_primary_preview",
  title: "USMLE CDT — Primary",
  brand: "alnafi_international",
  theme: "light_blue",
  fps: 25,
  width: 1080,
  height: 1920,
  scenes: [
    {
      id: "hook",
      type: "stat",
      sectionTag: "FOR PARENTS",
      durationInFrames: 175,
      content: {
        type: "stat",
        prefix: "SAR",
        value: 32436,
        label: "Saudi Riyal",
        context: "Average monthly salary",
        pills: ["📍 Saudi Arabia", "🎓 USMLE Doctors"],
      },
      bottomCard: {
        icon: "💰",
        title: "SAR 32,436 / month",
        subtitle: "Avg. for USMLE-qualified doctors in KSA",
      },
    },
    {
      id: "option",
      type: "feature",
      sectionTag: "THE OPTION",
      durationInFrames: 150,
      content: {
        type: "feature",
        icon: "🏥",
        headline: "USMLE CDT",
        pills: ["📚 Step 1 + Step 2 CK", "💻 100% Online", "🌍 Globally Recognized"],
        subtext: "Mentor-led preparation pathway",
      },
      bottomCard: {
        icon: "🎯",
        title: "USMLE Certification",
        subtitle: "Al Nafi International College",
      },
    },
    {
      id: "benefits",
      type: "list",
      sectionTag: "THE VALUE",
      durationInFrames: 175,
      content: {
        type: "list",
        headline: "What you get",
        items: [
          { title: "Live mentor sessions", subtitle: "Expert guidance weekly", icon: "👨‍🏫" },
          { title: "M.C.Q. bank access", subtitle: "5,000+ practice questions", icon: "📖" },
          { title: "Mock exams", subtitle: "Full timed simulations", icon: "📝" },
          { title: "Career support", subtitle: "Job placement guidance", icon: "💼" },
        ],
      },
      bottomCard: {
        icon: "✅",
        title: "Everything you need",
        subtitle: "To pass Step 1 & Step 2 CK",
      },
    },
    {
      id: "cta",
      type: "cta",
      sectionTag: "NEXT STEP",
      durationInFrames: 125,
      content: {
        type: "cta",
        headline: "WANT IT ALL?",
        subheadline: "Limited seats — apply now",
        bullets: ["Cost saving", "Time saving", "Globally recognized"],
        ctaText: "alnafi.com/usmle",
      },
      bottomCard: {
        icon: "🚀",
        title: "Enroll Today",
        subtitle: "Visit alnafi.com/usmle",
      },
    },
  ],
};

export const Root: React.FC = () => {
  const totalFrames = PREVIEW_CONFIG.scenes.reduce(
    (sum, s) => sum + s.durationInFrames,
    0
  );

  return (
    <Composition
      id="MarketingVideo"
      component={MarketingVideo}
      durationInFrames={totalFrames}
      fps={PREVIEW_CONFIG.fps}
      width={PREVIEW_CONFIG.width}
      height={PREVIEW_CONFIG.height}
      defaultProps={PREVIEW_CONFIG}
      calculateMetadata={async ({ props }) => {
        // Dynamically set duration from the props passed via --props flag
        const total = (props as VideoConfig).scenes.reduce(
          (sum, s) => sum + s.durationInFrames,
          0
        );
        return { durationInFrames: total || totalFrames };
      }}
    />
  );
};
