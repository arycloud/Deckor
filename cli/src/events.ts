export type EventType =
  | "started"
  | "progress"
  | "log"
  | "warning"
  | "error"
  | "completed"
  | "failed";

export interface PipelineEvent {
  type: EventType;
  stage?: string;
  message: string;
  percent?: number;
  data?: Record<string, unknown>;
  timestamp?: string;
}

export const STAGES = [
  "validate_inputs",
  "prepare_workspace",
  "normalize_script",
  "audio",
  "probe_audio",
  "render_slides",
  "build_timing",
  "render_video",
  "mux_audio",
  "validate_video",
  "write_report",
  "publish_outputs",
  "cleanup",
] as const;

export type Stage = (typeof STAGES)[number];

export const STAGE_LABELS: Record<Stage, string> = {
  validate_inputs: "Validate inputs",
  prepare_workspace: "Prepare workspace",
  normalize_script: "Normalize script",
  audio: "Audio",
  probe_audio: "Probe audio",
  render_slides: "Render slides",
  build_timing: "Build timing",
  render_video: "Render slide video",
  mux_audio: "Mux audio",
  validate_video: "Validate video",
  write_report: "Write report",
  publish_outputs: "Publish outputs",
  cleanup: "Cleanup",
};
