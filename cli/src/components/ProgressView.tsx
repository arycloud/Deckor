import React, { useState, useEffect } from "react";
import { Box, Text, Newline } from "ink";
import type { PipelineEvent, Stage } from "../events.js";
import { STAGES, STAGE_LABELS } from "../events.js";

interface Props {
  events: PipelineEvent[];
  currentStage: string;
  percent: number;
  status: "running" | "completed" | "failed";
  outputDir?: string;
  script: string;
  presentation: string;
  voiceId?: string;
}

const SPINNER = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"];

function useSpinner(): string {
  const [frame, setFrame] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setFrame((f) => (f + 1) % SPINNER.length), 80);
    return () => clearInterval(id);
  }, []);
  return SPINNER[frame]!;
}

function ProgressBar({ percent }: { percent: number }) {
  const width = 40;
  const filled = Math.round((percent / 100) * width);
  const bar = "█".repeat(filled) + "░".repeat(width - filled);
  return (
    <Box>
      <Text color="cyan">[</Text>
      <Text color="green">{bar.slice(0, filled)}</Text>
      <Text color="gray">{bar.slice(filled)}</Text>
      <Text color="cyan">]</Text>
      <Text> {percent}%</Text>
    </Box>
  );
}

function StageList({ currentStage, completedStages }: { currentStage: string; completedStages: Set<string> }) {
  return (
    <Box flexDirection="column" marginTop={1}>
      {STAGES.map((stage) => {
        const done = completedStages.has(stage);
        const active = currentStage === stage;
        const label = STAGE_LABELS[stage as Stage];
        const icon = done ? "✓" : active ? "›" : "·";
        const color = done ? "green" : active ? "cyan" : "gray";
        return (
          <Box key={stage}>
            <Text color={color}>{icon} {label}</Text>
          </Box>
        );
      })}
    </Box>
  );
}

export function ProgressView({
  events,
  currentStage,
  percent,
  status,
  outputDir,
  script,
  presentation,
  voiceId,
}: Props) {
  const spinner = useSpinner();
  const logs = events.filter((e) => e.type === "log" || e.type === "warning").slice(-6);
  const completedStages = new Set(
    STAGES.filter((s) =>
      events.some((e) => e.stage === s && (e.type === "progress" || e.type === "log"))
        && s !== currentStage
    )
  );

  const statusColor = status === "completed" ? "green" : status === "failed" ? "red" : "cyan";
  const statusIcon = status === "completed" ? "✓" : status === "failed" ? "✗" : spinner;

  return (
    <Box flexDirection="column" padding={1}>
      <Box marginBottom={1}>
        <Text bold color="cyan">Deckor</Text>
        <Text color="gray"> — PDF to Video Pipeline</Text>
      </Box>

      <Box flexDirection="column" marginBottom={1}>
        <Text color="gray">Script:       <Text color="white">{script}</Text></Text>
        <Text color="gray">Presentation: <Text color="white">{presentation}</Text></Text>
        {voiceId && <Text color="gray">Voice ID:     <Text color="white">{voiceId}</Text></Text>}
      </Box>

      <Box marginBottom={1}>
        <Text color={statusColor}>{statusIcon} </Text>
        <Text bold color={statusColor}>
          {status === "completed"
            ? "Pipeline complete"
            : status === "failed"
            ? "Pipeline failed"
            : `${currentStage.replace(/_/g, " ")}`}
        </Text>
      </Box>

      <ProgressBar percent={percent} />

      <StageList currentStage={currentStage} completedStages={completedStages} />

      {logs.length > 0 && (
        <Box flexDirection="column" marginTop={1} borderStyle="single" borderColor="gray" paddingX={1}>
          <Text color="gray" dimColor>Logs</Text>
          {logs.map((e, i) => (
            <Text key={i} color={e.type === "warning" ? "yellow" : "gray"} wrap="truncate">
              {e.message}
            </Text>
          ))}
        </Box>
      )}

      {status === "completed" && outputDir && (
        <Box marginTop={1}>
          <Text color="green">Output: </Text>
          <Text bold>{outputDir}</Text>
        </Box>
      )}

      {status === "failed" && (
        <Box marginTop={1}>
          <Text color="red">Pipeline failed. Check logs above for details.</Text>
        </Box>
      )}
    </Box>
  );
}
