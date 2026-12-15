import React, { useState, useEffect } from "react";
import { render } from "ink";
import { Command } from "commander";
import { z } from "zod";
import "dotenv/config";
import { ProgressView } from "../components/ProgressView.js";
import { spawnEngine } from "../process.js";
import type { PipelineEvent } from "../events.js";

const GenerateSchema = z.object({
  script: z.string().min(1, "Script path is required"),
  presentation: z.string().min(1, "Presentation path is required"),
  voiceId: z.string().optional(),
  audio: z.string().optional(),
  out: z.string().optional(),
  timingMode: z.enum(["equal", "markers", "elevenlabs_alignment"]).default("equal"),
  resolution: z.string().default("1920x1080"),
  fps: z.coerce.number().int().positive().default(30),
  elevenlabsModel: z.string().default("eleven_multilingual_v2"),
  elevenlabsOutputFormat: z.string().default("mp3_44100_128"),
  introSeconds: z.coerce.number().default(0),
  outroSeconds: z.coerce.number().default(0),
  backgroundColor: z.string().default("black"),
  keepTemp: z.boolean().default(false),
  cleanupOnFailure: z.boolean().default(false),
});

type GenerateOptions = z.infer<typeof GenerateSchema>;

function GenerateApp({ opts }: { opts: GenerateOptions }) {
  const [events, setEvents] = useState<PipelineEvent[]>([]);
  const [currentStage, setCurrentStage] = useState("validate_inputs");
  const [percent, setPercent] = useState(0);
  const [status, setStatus] = useState<"running" | "completed" | "failed">("running");
  const [outputDir, setOutputDir] = useState<string | undefined>();

  useEffect(() => {
    const proc = spawnEngine(
      {
        script: opts.script,
        presentation: opts.presentation,
        voiceId: opts.voiceId,
        audio: opts.audio,
        out: opts.out,
        timingMode: opts.timingMode,
        resolution: opts.resolution,
        fps: opts.fps,
        elevenlabsModel: opts.elevenlabsModel,
        elevenlabsOutputFormat: opts.elevenlabsOutputFormat,
        introSeconds: opts.introSeconds,
        outroSeconds: opts.outroSeconds,
        backgroundColor: opts.backgroundColor,
        keepTemp: opts.keepTemp,
        cleanupOnFailure: opts.cleanupOnFailure,
      },
      (event) => {
        setEvents((prev) => [...prev, event]);
        if (event.stage) setCurrentStage(event.stage);
        if (event.percent !== undefined) setPercent(event.percent);
        if (event.type === "completed") {
          setStatus("completed");
          setOutputDir(event.data?.output_dir as string | undefined);
        }
        if (event.type === "failed") {
          setStatus("failed");
        }
      },
      (code) => {
        if (code !== 0) setStatus("failed");
      }
    );

    return () => {
      proc.kill();
    };
  }, []);

  return (
    <ProgressView
      events={events}
      currentStage={currentStage}
      percent={percent}
      status={status}
      outputDir={outputDir}
      script={opts.script}
      presentation={opts.presentation}
      voiceId={opts.voiceId}
    />
  );
}

export function registerGenerateCommand(program: Command): void {
  program
    .command("generate")
    .description("Generate an MP4 video from a PDF and narration script")
    .requiredOption("-s, --script <path>", "Narration script (Markdown or TXT)")
    .requiredOption("-p, --presentation <path>", "Presentation PDF")
    .option("--voice-id <id>", "ElevenLabs voice ID", process.env["ELEVENLABS_VOICE_ID"])
    .option("--audio <path>", "Existing audio file (skips ElevenLabs)")
    .option("--out <path>", "Output folder")
    .option("--timing-mode <mode>", "Timing mode: equal|markers|elevenlabs_alignment", "equal")
    .option("--resolution <res>", "Video resolution", "1920x1080")
    .option("--fps <n>", "Frames per second", "30")
    .option("--elevenlabs-model <model>", "ElevenLabs model ID", "eleven_multilingual_v2")
    .option("--elevenlabs-output-format <fmt>", "ElevenLabs output format", "mp3_44100_128")
    .option("--intro-seconds <n>", "Hold seconds before narration", "0")
    .option("--outro-seconds <n>", "Hold seconds after narration", "0")
    .option("--background-color <color>", "Slide background color", "black")
    .option("--keep-temp", "Keep temp workspace after success", false)
    .option("--cleanup-on-failure", "Remove temp workspace on failure", false)
    .action((rawOpts) => {
      const parsed = GenerateSchema.safeParse({
        script: rawOpts.script,
        presentation: rawOpts.presentation,
        voiceId: rawOpts.voiceId,
        audio: rawOpts.audio,
        out: rawOpts.out,
        timingMode: rawOpts.timingMode,
        resolution: rawOpts.resolution,
        fps: rawOpts.fps,
        elevenlabsModel: rawOpts.elevenlabsModel,
        elevenlabsOutputFormat: rawOpts.elevenlabsOutputFormat,
        introSeconds: rawOpts.introSeconds,
        outroSeconds: rawOpts.outroSeconds,
        backgroundColor: rawOpts.backgroundColor,
        keepTemp: rawOpts.keepTemp,
        cleanupOnFailure: rawOpts.cleanupOnFailure,
      });

      if (!parsed.success) {
        console.error("Invalid options:");
        parsed.error.issues.forEach((i) => console.error(`  ${i.path.join(".")}: ${i.message}`));
        process.exit(1);
      }

      render(<GenerateApp opts={parsed.data} />);
    });
}
