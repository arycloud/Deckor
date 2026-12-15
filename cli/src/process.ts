import { execa } from "execa";
import type { ResultPromise } from "execa";
import path from "path";
import { fileURLToPath } from "url";
import type { PipelineEvent } from "./events.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = path.resolve(__dirname, "../../");
const VENV_PYTHON = path.resolve(PROJECT_ROOT, "../.venv/bin/python");

export interface EngineOptions {
  script: string;
  presentation: string;
  voiceId?: string;
  audio?: string;
  out?: string;
  timingMode?: string;
  resolution?: string;
  fps?: number;
  elevenlabsModel?: string;
  elevenlabsOutputFormat?: string;
  introSeconds?: number;
  outroSeconds?: number;
  backgroundColor?: string;
  keepTemp?: boolean;
  cleanupOnFailure?: boolean;
}

function buildArgs(opts: EngineOptions): string[] {
  const args = [
    "-m", "video_pipeline.cli",
    "generate",
    "--script", opts.script,
    "--presentation", opts.presentation,
  ];

  if (opts.voiceId) args.push("--voice-id", opts.voiceId);
  if (opts.audio) args.push("--audio", opts.audio);
  if (opts.out) args.push("--out", opts.out);
  if (opts.timingMode) args.push("--timing-mode", opts.timingMode);
  if (opts.resolution) args.push("--resolution", opts.resolution);
  if (opts.fps !== undefined) args.push("--fps", String(opts.fps));
  if (opts.elevenlabsModel) args.push("--elevenlabs-model", opts.elevenlabsModel);
  if (opts.elevenlabsOutputFormat) args.push("--elevenlabs-output-format", opts.elevenlabsOutputFormat);
  if (opts.introSeconds !== undefined) args.push("--intro-seconds", String(opts.introSeconds));
  if (opts.outroSeconds !== undefined) args.push("--outro-seconds", String(opts.outroSeconds));
  if (opts.backgroundColor) args.push("--background-color", opts.backgroundColor);
  if (opts.keepTemp) args.push("--keep-temp");
  if (opts.cleanupOnFailure) args.push("--cleanup-on-failure");

  return args;
}

export function spawnEngine(
  opts: EngineOptions,
  onEvent: (event: PipelineEvent) => void,
  onExit: (code: number | null) => void
): ResultPromise {
  const proc = execa(VENV_PYTHON, buildArgs(opts), {
    cwd: PROJECT_ROOT,
    env: { ...process.env },
    reject: false,
  });

  proc.stdout?.on("data", (chunk: Buffer) => {
    const lines = chunk.toString().split("\n");
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      try {
        const event = JSON.parse(trimmed) as PipelineEvent;
        onEvent(event);
      } catch {
        // Non-JSON stdout line (Prefect internal logs) — emit as log
        onEvent({ type: "log", stage: "engine", message: trimmed });
      }
    }
  });

  proc.stderr?.on("data", (chunk: Buffer) => {
    const text = chunk.toString().trim();
    if (text) {
      onEvent({ type: "log", stage: "engine", message: `[stderr] ${text}` });
    }
  });

  proc.on("close", (code) => {
    onExit(code);
  });

  return proc;
}
