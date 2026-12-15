from __future__ import annotations

import argparse
import os
import re
import shlex
from datetime import datetime
from pathlib import Path
from typing import Literal

from rich.align import Align
from rich.console import Group
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.events import Key
from textual.widgets import Input, RichLog, Static

# ── Rich markup helpers ───────────────────────────────────────────────────────

def _ac(s: str) -> str:   return f"[bold cyan]{s}[/bold cyan]"
def _ok(s: str) -> str:   return f"[bold green]{s}[/bold green]"
def _err(s: str) -> str:  return f"[bold red]{s}[/bold red]"
def _warn(s: str) -> str: return f"[yellow]{s}[/yellow]"
def _dim(s: str) -> str:  return f"[dim]{s}[/dim]"
def _b(s: str) -> str:    return f"[bold]{s}[/bold]"
def _cy(s: str) -> str:   return f"[cyan]{s}[/cyan]"


_BANNER = (
    " ██████╗ ███████╗ ██████╗██╗  ██╗ ██████╗ ██████╗ \n"
    " ██╔══██╗██╔════╝██╔════╝██║ ██╔╝██╔═══██╗██╔══██╗\n"
    " ██║  ██║█████╗  ██║     █████╔╝ ██║   ██║██████╔╝\n"
    " ██║  ██║██╔══╝  ██║     ██╔═██╗ ██║   ██║██╔══██╗\n"
    " ██████╔╝███████╗╚██████╗██║  ██╗╚██████╔╝██║  ██║\n"
    " ╚═════╝ ╚══════╝ ╚═════╝╚═╝  ╚═╝ ╚═════╝ ╚═╝  ╚═╝"
)


# ── Input with history ────────────────────────────────────────────────────────

class CommandInput(Input):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._history: list[str] = []
        self._idx = -1
        self._draft = ""

    async def _on_key(self, event: Key) -> None:
        if event.key == "up":
            event.prevent_default()
            if not self._history:
                return
            if self._idx == -1:
                self._draft = self.value
                self._idx = len(self._history) - 1
            elif self._idx > 0:
                self._idx -= 1
            self.value = self._history[self._idx]
            self.action_end()
        elif event.key == "down":
            event.prevent_default()
            if self._idx == -1:
                return
            self._idx += 1
            if self._idx >= len(self._history):
                self._idx = -1
                self.value = self._draft
            else:
                self.value = self._history[self._idx]
            self.action_end()

    def push(self, cmd: str) -> None:
        if cmd.strip() and (not self._history or self._history[-1] != cmd):
            self._history.append(cmd)
        self._idx = -1
        self._draft = ""


# ── App ───────────────────────────────────────────────────────────────────────

class DeckorApp(App[None]):

    CSS = """
    Screen {
        background: #000000;
    }

    Header { display: none; }
    Footer { display: none; }

    /* ── welcome banner ── */
    #banner {
        height: auto;
        width: 100%;
        background: #000000;
        padding: 2 2;
    }

    /* ── general command output (/help /set /status) ── */
    #output {
        display: none;
        height: 1fr;
        width: 100%;
        background: #000000;
        padding: 0 2;
        border: none;
        overflow-y: scroll;
        overflow-x: hidden;
        scrollbar-size: 1 1;
        scrollbar-size-vertical: 1;
        scrollbar-background: #000000;
        scrollbar-color: #1c1c1c;
        scrollbar-corner-color: #000000;
    }

    /* ── run mode: command pinned at top ── */
    #run-header {
        display: none;
        height: auto;
        width: 100%;
        background: #000000;
        padding: 1 4;
        border-bottom: solid #111111;
    }

    /* ── run mode: full-screen progress container ── */
    #run-center {
        display: none;
        height: 1fr;
        width: 100%;
        background: #000000;
    }

    /* ── progress log: fills the entire run-center area ── */
    #progress-log {
        width: 100%;
        height: 1fr;
        background: #000000;
        border: none;
        padding: 0 2;
        overflow-y: scroll;
        overflow-x: hidden;
        scrollbar-size: 1 1;
        scrollbar-background: #000000;
        scrollbar-color: #1c1c1c;
        scrollbar-corner-color: #000000;
    }

    /* ── status line ── */
    #statusbar {
        height: 1;
        width: 100%;
        background: #000000;
        color: #3f3f3f;
        padding: 0 2;
        border-top: solid #1c1c1c;
    }

    /* ── prompt row ── */
    #input-row {
        height: 3;
        width: 100%;
        background: #000000;
        border-top: solid #222222;
        layout: horizontal;
        align: left middle;
        padding: 0 2;
    }

    #prompt-glyph {
        width: 3;
        color: cyan;
        text-style: bold;
        content-align: left middle;
        padding: 0 1 0 0;
    }

    CommandInput {
        width: 1fr;
        background: transparent;
        border: none;
        padding: 0;
        color: #ffffff;
    }
    CommandInput:focus {
        background: transparent;
        border: none;
    }
    """

    BINDINGS = [
        Binding("ctrl+c", "quit",         show=False),
        Binding("ctrl+l", "clear_output", show=False),
    ]

    _ANSI_RE = re.compile(r"\[/?[a-zA-Z#0-9 _.,@:]*\]")   # strip Rich markup tags

    def __init__(self, prefill: dict | None = None, auto_start: bool = False):
        super().__init__()
        self._auto_start = auto_start
        self._pipeline_running = False
        self._mode: Literal["banner", "output", "run"] = "banner"
        self._pipeline_gen: int = 0
        self._run_log_path: Path | None = None
        self._run_log_fh = None
        p = prefill or {}
        self._cfg: dict[str, str] = {
            "excel":        p.get("excel",        ""),
            "state":        p.get("state",        ""),
            "script":       p.get("script",       ""),
            "presentation": p.get("presentation", ""),
            "audio":        p.get("audio",        ""),
            "lang":         p.get("lang",         "en"),
            "speaker":      p.get("speaker",      ""),
            "voice_id":        p.get("voice_id",        ""),
            "voice_speed":     p.get("voice_speed",     "0.9"),
            "voice_stability": p.get("voice_stability", "0.35"),
            "out":             p.get("out",              ""),
            "timing_mode":  p.get("timing_mode",  "equal"),
        }

    # ── layout ────────────────────────────────────────────────────────────────

    def compose(self) -> ComposeResult:
        yield Static(id="banner")
        yield RichLog(id="output", highlight=False, markup=True, wrap=True)
        yield Static("", id="run-header")
        with Vertical(id="run-center"):
            yield RichLog(id="progress-log", highlight=False, markup=True, wrap=True)
        yield Static("", id="statusbar")
        with Horizontal(id="input-row"):
            yield Static("❯", id="prompt-glyph")
            yield CommandInput(placeholder="", id="cmd-input")

    def on_mount(self) -> None:
        self._setup_banner()
        self._refresh_status()
        self.query_one("#cmd-input", CommandInput).focus()
        if self._auto_start:
            self.call_after_refresh(lambda: self._dispatch("/generate"))

    # ── banner ────────────────────────────────────────────────────────────────

    def _setup_banner(self) -> None:
        parts: list = [
            Text(""),
            Align(Text(_BANNER, style="bold cyan"), "center"),
            Text(""),
            Align(Text("PDF + narration → MP4 pipeline  ·  v0.1.0", style="dim"), "center"),
            Text(""),
            Align(Text("Type /help for commands or run everything at once:", style="dim"), "center"),
            Align(
                Text("/generate --script docs/script.md [--pdf slides.pdf] --speaker faisal", style="dim"),
                "center",
            ),
            Text(""),
        ]

        if any(self._cfg.values()):
            parts.append(Align(Text("Arguments pre-filled from CLI:", style="dim"), "center"))
            for k, v in self._cfg.items():
                if v:
                    t = Text()
                    t.append(f"  {k:<14}", style="dim")
                    t.append(v, style="cyan")
                    parts.append(Align(t, "center"))
            parts.append(Text(""))

        self.query_one("#banner", Static).update(Group(*parts))

    # ── view-mode switching ───────────────────────────────────────────────────

    def _switch_to_banner(self) -> None:
        self._mode = "banner"
        self.query_one("#banner").display         = True
        self.query_one("#output").display         = False
        self.query_one("#run-header").display     = False
        self.query_one("#run-center").display     = False

    def _switch_to_output(self) -> None:
        if self._mode == "output":
            return
        self._mode = "output"
        self.query_one("#banner").display         = False
        self.query_one("#output").display         = True
        self.query_one("#run-header").display     = False
        self.query_one("#run-center").display     = False

    def _switch_to_run(self, cmd_text: str) -> None:
        self._mode = "run"
        self.query_one("#banner").display         = False
        self.query_one("#output").display         = False
        hdr = Text()
        hdr.append("  ❯  ", style="bold cyan")
        hdr.append(cmd_text, style="bold")
        self.query_one("#run-header", Static).update(hdr)
        self.query_one("#run-header").display     = True
        self.query_one("#run-center").display     = True
        self.query_one("#progress-log", RichLog).clear()

    # ── status bar ────────────────────────────────────────────────────────────

    def _refresh_status(self, percent: int | None = None) -> None:
        c = self._cfg
        nm = lambda p: Path(p).name if p else "—"

        def kv(k: str, v: str) -> str:
            val = f"[cyan]{v}[/cyan]" if v and v != "—" else "[dim]—[/dim]"
            return f"[dim]{k}[/dim] {val}"

        if c["audio"]:
            audio_key, audio_val = "audio",   nm(c["audio"])
        elif c["speaker"]:
            audio_key, audio_val = "speaker", c["speaker"]
        else:
            audio_key, audio_val = "voice",   c["voice_id"][:12] if c["voice_id"] else ""

        pdf_val = nm(c["presentation"]) if c["presentation"] else "(auto)"
        if c.get("excel"):
            parts = [
                kv("excel",    nm(c["excel"])),
                *([kv("state", c["state"])] if c.get("state") else []),
                kv(audio_key,  audio_val or "—"),
                kv("lang",     c.get("lang", "en")),
                kv("timing",   c["timing_mode"]),
            ]
        else:
            parts = [
                kv("script",   nm(c["script"])),
                kv("pdf",      pdf_val),
                kv(audio_key,  audio_val or "—"),
                kv("lang",     c.get("lang", "en")),
                kv("timing",   c["timing_mode"]),
            ]

        if self._pipeline_running:
            pct   = f" {percent}%" if percent is not None else ""
            state = f"[bold yellow]● running{pct}[/bold yellow]"
        else:
            state = "[dim]● idle[/dim]"

        sep = "  [dim]·[/dim]  "
        self.query_one("#statusbar", Static).update(
            "  " + sep.join(parts) + f"  {state}"
        )

    # ── log file helpers ──────────────────────────────────────────────────────

    def _log_open(self, out_dir: Path | None) -> None:
        """Open run.log in *out_dir* (or a temp fallback) for the current run."""
        self._log_close()
        try:
            base = out_dir if out_dir else Path.cwd()
            base.mkdir(parents=True, exist_ok=True)
            self._run_log_path = base / "run.log"
            self._run_log_fh   = open(self._run_log_path, "a", encoding="utf-8")
            self._run_log_fh.write(
                f"\n{'─'*60}\n"
                f"Deckor run  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"{'─'*60}\n"
            )
        except Exception:
            self._run_log_fh   = None
            self._run_log_path = None

    def _log_write(self, text: str) -> None:
        if self._run_log_fh:
            plain = self._ANSI_RE.sub("", text)   # strip Rich markup
            self._run_log_fh.write(plain + "\n")
            self._run_log_fh.flush()

    def _log_close(self) -> None:
        if self._run_log_fh:
            try:
                self._run_log_fh.close()
            except Exception:
                pass
            self._run_log_fh = None

    # ── output helpers ────────────────────────────────────────────────────────

    def _out(self, text: str) -> None:
        """Write to the general output log; switches to output mode."""
        self._switch_to_output()
        self.query_one("#output", RichLog).write(text)

    def _progress_out(self, text: str) -> None:
        """Write to the full-screen progress log and mirror to run.log."""
        self.query_one("#progress-log", RichLog).write(text)
        self._log_write(text)

    # ── command handling ──────────────────────────────────────────────────────

    @on(Input.Submitted, "#cmd-input")
    def _on_submit(self, event: Input.Submitted) -> None:
        raw = event.value.strip()
        if not raw:
            return
        inp = self.query_one("#cmd-input", CommandInput)
        inp.push(raw)
        inp.clear()
        self._dispatch(raw)

    def _dispatch(self, raw: str) -> None:
        parts = raw.strip().split(None, 1)
        verb  = parts[0].lower() if parts else ""
        rest  = parts[1].strip() if len(parts) > 1 else ""

        match verb:
            case "/help"  | "help":            self._cmd_help()
            case "/set"   | "set":             self._cmd_set(rest.split(None, 1))
            case "/status"| "/config" \
               | "status" | "config":          self._cmd_status()
            case "/generate" | "/run" \
               | "generate"  | "run":          self._cmd_generate(raw, rest)
            case "/stop"  | "stop":            self._cmd_stop()
            case "/clear" | "clear":           self._cmd_clear()
            case "/quit"  | "/exit" \
               | "quit"   | "exit" | "q":      self.exit()
            case _:
                self._out(
                    f"\n  [bold cyan]❯[/bold cyan]  [bold]{raw}[/bold]\n"
                    f"  {_err('✗')}  unknown command: {_dim(raw)}  "
                    f"— try {_cy('/help')}"
                )

    # ── /help ─────────────────────────────────────────────────────────────────

    def _cmd_help(self) -> None:
        from rich.rule import Rule
        o = self.query_one("#output", RichLog)
        self._switch_to_output()
        W = 52

        def row(cmd: str, desc: str = "") -> None:
            if not cmd:
                o.write("")
                return
            c = f"[cyan]{cmd}[/cyan]"
            d = f"[dim]{desc}[/dim]" if desc else ""
            o.write(f"  {c:<{W + 13}}{d}", expand=True)

        o.write(f"\n  [bold cyan]❯[/bold cyan]  [bold]/help[/bold]")
        o.write("")
        o.write(f"  [bold]Commands[/bold]", expand=True)
        o.write(Rule(style="dim #1c1c1c"), expand=True)
        row("/generate --excel P --state 'New York' --speaker N", "single state from campaign Excel")
        row("/generate --excel P [--speaker N] [--lang L]",      "run from slide-by-slide Excel")
        row("/generate --script P [--pdf P] [--speaker N]",      "run from script + PDF")
        row("")
        row("/set excel   <path>",   "Excel data sheet  (.xlsx) — auto-sources script + PDF + timing")
        row("/set state   <name>",   "state name to process from campaign Excel  (e.g. 'New York')")
        row("/set script  <path>",   "narration script  .md or .txt  (not needed when --excel set)")
        row("/set pdf     <path>",   "presentation PDF/PPTX  (optional — auto-generated if omitted)")
        row("/set audio   <path>",   "existing audio  (skips ElevenLabs API)")
        row("/set lang    <lang>",    "language: english/en (default) · urdu/ur")
        row("/set speaker <name>",   "speaker name → loads key+voice from .env  (e.g. faisal, asad)")
        row("/set voice   <id>",     "ElevenLabs voice ID  (overrides speaker)")
        row("/set speed  <0.7-1.2>", "voice speed — 0.9 default (slower) · 1.0 native · 1.2 faster")
        row("/set stability <0-1>",  "voice dynamics — 0.35 default (expressive) · 1.0 flat/monotone")
        row("/set out     <path>",   "output folder  (auto-named if blank)")
        row("/set timing  <mode>",   "equal · markers · elevenlabs_alignment")
        row("")
        row("/status",  "show saved config")
        row("/stop",    "abort a running pipeline")
        row("/clear",   "return to welcome screen")
        row("/quit",    "exit")
        o.write(Rule(style="dim #1c1c1c"), expand=True)
        o.write(Align(Text("↑↓ history  ·  Ctrl+L clear  ·  Ctrl+C quit", style="dim"), "center"), expand=True)
        o.write("")

    # ── /set ──────────────────────────────────────────────────────────────────

    def _cmd_set(self, args: list[str]) -> None:
        self._out(f"\n  [bold cyan]❯[/bold cyan]  [bold]/set {' '.join(args)}[/bold]")
        if len(args) < 2:
            self._out(f"  {_err('✗')}  usage: /set [cyan]<key> <value>[/cyan]")
            return

        key, val = args[0].lower(), args[1]
        key_map = {
            "excel":        "excel",
            "xlsx":         "excel",
            "state":        "state",
            "script":       "script",
            "pdf":          "presentation",
            "presentation": "presentation",
            "audio":        "audio",
            "lang":         "lang",
            "language":     "lang",
            "speaker":      "speaker",
            "voice":           "voice_id",
            "voice_id":        "voice_id",
            "voice_speed":     "voice_speed",
            "speed":           "voice_speed",
            "voice_stability": "voice_stability",
            "stability":       "voice_stability",
            "out":          "out",
            "output":       "out",
            "timing":       "timing_mode",
            "timing_mode":  "timing_mode",
        }

        if key not in key_map:
            self._out(
                f"  {_err('✗')}  unknown key [dim]{key}[/dim]  "
                f"— valid: [dim]script · pdf · audio · lang · speaker · voice · out · timing[/dim]"
            )
            return

        cfg_key = key_map[key]

        if cfg_key == "timing_mode" and val not in (
            "equal", "markers", "elevenlabs_alignment"
        ):
            self._out(
                f"  {_err('✗')}  invalid mode — "
                f"[dim]equal · markers · elevenlabs_alignment[/dim]"
            )
            return

        if cfg_key in ("script", "presentation", "audio") and val and not Path(val).exists():
            self._out(f"  {_warn('⚠')}  [dim]not found: {val}  (saved anyway)[/dim]")

        self._cfg[cfg_key] = val
        disp = Path(val).name if cfg_key in ("script", "presentation", "audio", "out") and val else val
        self._out(f"  {_ok('✓')}  [dim]{cfg_key}[/dim]  [cyan]{disp or '(cleared)'}[/cyan]")
        self._refresh_status()

    # ── /status ───────────────────────────────────────────────────────────────

    def _cmd_status(self) -> None:
        self._out(f"\n  [bold cyan]❯[/bold cyan]  [bold]/status[/bold]")
        o = self.query_one("#output", RichLog)
        o.write("")
        for k, v in self._cfg.items():
            val_str = f"[cyan]{v}[/cyan]" if v else "[dim](not set)[/dim]"
            o.write(f"  [dim]{k:<16}[/dim]{val_str}")
        o.write("")

    # ── /generate ─────────────────────────────────────────────────────────────

    def _cmd_generate(self, raw: str, inline: str = "") -> None:
        if self._pipeline_running:
            if self._mode == "run":
                self._progress_out(f"  {_warn('⚠')}  [dim]already running — type[/dim] [cyan]/stop[/cyan] [dim]to abort[/dim]")
            else:
                self._out(f"\n  [bold cyan]❯[/bold cyan]  [bold]{raw}[/bold]\n"
                          f"  {_warn('⚠')}  [dim]pipeline is running — type[/dim] [cyan]/stop[/cyan] [dim]to abort[/dim]")
            return

        overrides: dict[str, str] = {}
        if inline.strip():
            try:
                ap = argparse.ArgumentParser(add_help=False, exit_on_error=False)
                ap.add_argument("--excel",   "-e")
                ap.add_argument("--state")
                ap.add_argument("--script",  "-s")
                ap.add_argument("--pdf", "--presentation", "-p", dest="pdf")
                ap.add_argument("--audio",   "-a")
                ap.add_argument("--lang",    "--language",  dest="lang")
                ap.add_argument("--speaker", dest="speaker")
                ap.add_argument("--voice",        "--voice-id",        dest="voice")
                ap.add_argument("--voice-speed",  "--speed",           dest="voice_speed",     type=float)
                ap.add_argument("--voice-stability", "--stability",    dest="voice_stability", type=float)
                ap.add_argument("--out",     "-o")
                ap.add_argument("--timing",  "--timing-mode", dest="timing")
                ns, _ = ap.parse_known_args(shlex.split(inline))
                if ns.excel:    overrides["excel"]        = ns.excel
                if ns.state:    overrides["state"]        = ns.state
                if ns.script:   overrides["script"]       = ns.script
                if ns.pdf:      overrides["presentation"] = ns.pdf
                if ns.audio:    overrides["audio"]        = ns.audio
                if ns.lang:     overrides["lang"]         = ns.lang
                if ns.speaker:  overrides["speaker"]      = ns.speaker
                if ns.voice:            overrides["voice_id"]        = ns.voice
                if ns.voice_speed is not None:  overrides["voice_speed"]  = str(ns.voice_speed)
                if ns.voice_stability is not None: overrides["voice_stability"] = str(ns.voice_stability)
                if ns.out:      overrides["out"]           = ns.out
                if ns.timing:   overrides["timing_mode"]  = ns.timing
            except Exception as exc:
                self._out(f"\n  [bold cyan]❯[/bold cyan]  [bold]{raw}[/bold]\n"
                          f"  {_err('✗')}  [dim]{exc}[/dim]")
                return

        merged = {**self._cfg, **overrides}

        errs: list[str] = []
        if not merged.get("excel") and not merged["script"]:
            errs.append(
                f"provide [cyan]--excel <path>[/cyan]  [dim]or[/dim]  [cyan]--script <path>[/cyan]"
            )
        if not merged["audio"] and not merged.get("speaker") and not merged["voice_id"]:
            errs.append(
                f"provide [cyan]--speaker <name>[/cyan]  [dim]or[/dim]  "
                f"[cyan]--audio <path>[/cyan]  [dim]or[/dim]  [cyan]--voice <id>[/cyan]"
            )
        if errs:
            self._out(f"\n  [bold cyan]❯[/bold cyan]  [bold]{raw}[/bold]")
            for e in errs:
                self._out(f"  {_err('✗')}  {e}")
            return

        for k, v in overrides.items():
            self._cfg[k] = v

        from video_pipeline.config import RunConfig
        try:
            cfg = RunConfig(
                excel_path=merged.get("excel") or None,
                state=merged.get("state", ""),
                script=merged["script"] or None,
                presentation=merged["presentation"] or None,
                audio=Path(merged["audio"]) if merged["audio"] else None,
                lang=merged.get("lang", "en"),
                speaker=merged.get("speaker", ""),
                voice_id=merged.get("voice_id", ""),
                elevenlabs_speed=float(merged.get("voice_speed", 0.9)),
                elevenlabs_stability=float(merged.get("voice_stability", 0.35)),
                out=Path(merged["out"]) if merged["out"] else None,
                timing_mode=merged.get("timing_mode", "equal"),  # type: ignore[arg-type]
            )
        except Exception as exc:
            self._out(f"\n  [bold cyan]❯[/bold cyan]  [bold]{raw}[/bold]\n"
                      f"  {_err('✗')}  {exc}")
            return

        self._pipeline_gen += 1
        self._pipeline_running = True
        self._refresh_status()

        # open run.log in the configured output dir (or cwd fallback)
        self._log_open(Path(merged["out"]) if merged.get("out") else None)

        # Switch to run mode: command pinned top, progress fills screen
        self._switch_to_run(raw)
        self._run_pipeline(cfg, self._pipeline_gen)

    # ── worker ────────────────────────────────────────────────────────────────

    @work(thread=True, name="pipeline")
    def _run_pipeline(self, cfg, gen: int) -> None:
        from video_pipeline import events
        from video_pipeline.runner import run_pipeline

        events.set_handler(
            lambda e: self.call_from_thread(self._on_event, e, gen)
        )
        try:
            run_pipeline(cfg)
        except Exception:
            pass  # run_pipeline already emitted the 'failed' event before raising
        finally:
            events.set_handler(None)
            self.call_from_thread(self._safe_reset_running, gen)

    # ── event handler ─────────────────────────────────────────────────────────

    def _on_event(self, event: dict, gen: int = 0) -> None:
        if gen != self._pipeline_gen:
            return
        kind    = event.get("type", "")
        message = event.get("message", "")
        percent = event.get("percent")
        data    = event.get("data") or {}

        self._refresh_status(percent)

        if kind in ("progress", "started"):
            self._progress_out(f"  [cyan]›[/cyan]  {message}")

        elif kind == "log":
            self._progress_out(f"     [dim]{message}[/dim]")

        elif kind == "warning":
            self._progress_out(f"  {_warn('⚠')}  [yellow]{message}[/yellow]")

        elif kind == "completed":
            out_dir = data.get("output_dir", "")
            self._progress_out("")
            self._progress_out(f"  {_ok('✓')}  [bold]done[/bold]")
            if out_dir:
                try:
                    disp = str(Path(out_dir).relative_to(Path.cwd()))
                except ValueError:
                    disp = str(out_dir).replace(str(Path.home()), "~")
                self._progress_out(f"     [dim]→[/dim]  [cyan]{disp}[/cyan]")
                self._progress_out(f"     [dim]final.mp4  ·  narration.mp3  ·  validation.md[/dim]")
            if self._run_log_path:
                self._progress_out(f"     [dim]run.log   →  {self._run_log_path}[/dim]")
            self._progress_out("")
            self._log_close()
            self._pipeline_running = False
            self._refresh_status()

        elif kind == "failed":
            self._progress_out("")
            self._progress_out(f"  {_err('✗')}  [bold]pipeline failed[/bold]")
            if message:
                self._progress_out(f"     [dim]{message}[/dim]")
            if self._run_log_path:
                self._progress_out(f"     [dim]full log  →  {self._run_log_path}[/dim]")
            self._progress_out("")
            self._log_close()
            self._pipeline_running = False
            self._refresh_status()

    # ── helpers / actions ─────────────────────────────────────────────────────

    def _safe_reset_running(self, gen: int = 0) -> None:
        if gen == self._pipeline_gen and self._pipeline_running:
            self._pipeline_running = False
            self._refresh_status()

    def _cmd_stop(self) -> None:
        if not self._pipeline_running:
            if self._mode == "run":
                self._progress_out(f"  {_dim('nothing is running')}")
            else:
                self._out(f"\n  [bold cyan]❯[/bold cyan]  [bold]/stop[/bold]\n"
                          f"  {_dim('nothing is running')}")
            return
        self._pipeline_gen += 1
        self._pipeline_running = False
        self._refresh_status()
        self._progress_out(
            f"  {_warn('⚠')}  [yellow]stopped — run[/yellow] [cyan]/generate[/cyan] [yellow]to restart[/yellow]"
        )

    def _cmd_clear(self) -> None:
        self.query_one("#output", RichLog).clear()
        self.query_one("#progress-log", RichLog).clear()
        self._switch_to_banner()

    def action_clear_output(self) -> None:
        self._cmd_clear()
