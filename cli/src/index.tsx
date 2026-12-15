#!/usr/bin/env node
import { Command } from "commander";
import { registerGenerateCommand } from "./commands/generate.js";

const program = new Command();

program
  .name("deckor")
  .description("PDF + narration → MP4 video generation CLI")
  .version("0.1.0");

registerGenerateCommand(program);

program.parse();
