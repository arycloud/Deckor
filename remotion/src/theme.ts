export interface ThemeConfig {
  background: {
    gradients: string[];   // top→bottom gradient stops
    rayColor: string;
    particleColor: string;
  };
  brand: {
    primary: string;
    secondary: string;
    light: string;
    text: string;
    textMuted: string;
  };
  tag: {
    background: string;
    border: string;
    text: string;
  };
  card: {
    background: string;
    border: string;
    shadow: string;
  };
  waveform: string;
  progressBar: string;
  statValue: string;     // big number color
}

export const themes: Record<string, ThemeConfig> = {
  light_blue: {
    background: {
      gradients: ["#deeeff", "#f0f8ff", "#ffffff"],
      rayColor: "rgba(120, 180, 255, 0.10)",
      particleColor: "rgba(80, 150, 240, 0.22)",
    },
    brand: {
      primary: "#1B72D4",
      secondary: "#0a50a8",
      light: "#e0efff",
      text: "#0d2a5e",
      textMuted: "#667788",
    },
    tag: {
      background: "rgba(255,255,255,0.92)",
      border: "#1B72D4",
      text: "#1B72D4",
    },
    card: {
      background: "rgba(255,255,255,0.95)",
      border: "rgba(27,114,212,0.14)",
      shadow: "0 8px 28px rgba(0,0,0,0.10)",
    },
    waveform: "#1B72D4",
    progressBar: "#1B72D4",
    statValue: "#c0392b",
  },
  dark_green: {
    background: {
      gradients: ["#0a1f14", "#0d2a1a", "#091520"],
      rayColor: "rgba(0, 180, 90, 0.07)",
      particleColor: "rgba(180, 255, 210, 0.28)",
    },
    brand: {
      primary: "#00cc66",
      secondary: "#009944",
      light: "#0a2a18",
      text: "#f0fff5",
      textMuted: "#88ccaa",
    },
    tag: {
      background: "rgba(0,0,0,0.55)",
      border: "#00cc66",
      text: "#00cc66",
    },
    card: {
      background: "rgba(255,255,255,0.07)",
      border: "rgba(0,200,100,0.18)",
      shadow: "0 8px 28px rgba(0,0,0,0.40)",
    },
    waveform: "#00cc66",
    progressBar: "#00cc66",
    statValue: "#00cc66",
  },
};
