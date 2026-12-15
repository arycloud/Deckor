export type ThemeName = "light_blue" | "dark_green";
export type Brand = "alnafi_international" | "alnafi_academy";

export interface BottomCard {
  icon?: string;
  title: string;
  subtitle?: string;
}

// ── Scene content types ────────────────────────────────────────────────────────

export interface StatContent {
  type: "stat";
  prefix?: string;     // e.g. "SAR"
  value: number;
  suffix?: string;     // e.g. "/month"
  label: string;       // e.g. "Saudi Riyal"
  context?: string;    // e.g. "Average monthly salary"
  pills?: string[];    // small context chips e.g. ["📍 Saudi Arabia"]
}

export interface ListContent {
  type: "list";
  headline: string;
  items: Array<{
    title: string;
    subtitle?: string;
    icon?: string;
  }>;
}

export interface FeatureContent {
  type: "feature";
  icon: string;        // emoji for central element
  headline: string;
  pills: string[];     // 2–3 feature chips at top
  subtext?: string;
}

export interface CTAContent {
  type: "cta";
  headline: string;
  subheadline?: string;
  bullets: string[];
  ctaText?: string;    // e.g. "alnafi.com/usmle"
}

export type SceneContent = StatContent | ListContent | FeatureContent | CTAContent;

// ── Scene ─────────────────────────────────────────────────────────────────────

export interface Scene {
  id: string;
  type: "stat" | "list" | "feature" | "cta";
  sectionTag: string;
  durationInFrames: number;
  content: SceneContent;
  bottomCard: BottomCard;
  audioFile?: string;  // filename under public/audio/
}

// ── Top-level video config (passed as Remotion props) ─────────────────────────

export interface VideoConfig {
  id: string;
  title: string;
  brand: Brand;
  theme: ThemeName;
  fps: number;
  width: number;
  height: number;
  scenes: Scene[];
}
