# Deckor

Deckor is a set of Python tools for turning scripts, spreadsheets, articles, and presentation PDFs into narrated videos or podcast audio. It includes a terminal UI, a Remotion-based marketing video renderer, and a small TypeScript CLI.

## Requirements

- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- Node.js and npm
- FFmpeg and ffprobe available on `PATH`

Some workflows also use external APIs. Add only the keys needed for the workflow to your local `.env` file.

## Setup

```bash
uv sync --extra dev
cp .env.example .env
npm ci
npm --prefix remotion ci
npm run build
```

Edit `.env` and replace the example values with your own credentials. Never commit `.env`; `.env.example` documents the supported environment variables.

To use FFmpeg from a non-standard location, set `FFMPEG_BIN` in `.env` or your shell environment.

## Available tools

Run the Python commands from the project directory:

```bash
uv run deckor                 # Open the interactive video-generation UI
uv run deckor --help
uv run podcast --help         # Generate podcast audio from an article or workbook
uv run mktvid --help          # Generate motion-graphics videos from PDF scripts
```

The Remotion project can be previewed and rendered separately:

```bash
npm --prefix remotion run studio
npm --prefix remotion run render
```

The TypeScript CLI is compiled with `npm run build`.

## Tests

```bash
uv run pytest
npm run build
```

Generated media, temporary workspaces, caches, logs, local credentials, and dependency directories are excluded from Git. Input documents and generated videos are intentionally not included; provide your own inputs when running a pipeline.
