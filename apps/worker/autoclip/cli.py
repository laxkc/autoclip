"""Phase 1 CLI: `autoclip process VIDEO.mp4 --preset funny` (docs/07)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from . import config
from .pipeline import apply_trim, run_analysis, select_clips
from .stages import ingest, render

app = typer.Typer(add_completion=False, no_args_is_help=True)
console = Console()
logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")


def _fmt(sec: float) -> str:
    return f"{int(sec) // 60:02d}:{int(sec) % 60:02d}"


@app.command()
def process(
    video: Path = typer.Argument(..., exists=True, readable=True,
                                 help="Video file to process (MP4 etc.)"),
    preset: str = typer.Option("auto", help="auto|funny|emotional|educational|viral|best10"),
    rights: str = typer.Option("owned", help="owned|permitted|cc|analysis_only"),
    top: Optional[int] = typer.Option(None, help="Override number of clips"),
    fast: bool = typer.Option(False, help="Whisper tiny instead of medium (smoke tests)"),
    no_llm: bool = typer.Option(False, "--no-llm", help="Skip Claude, signal-only scores"),
    no_render: bool = typer.Option(False, "--no-render", help="Stop after scoring"),
    focus: str = typer.Option("", help="Optional focus hint for the profiling pass"),
    force: bool = typer.Option(False, help="Re-run all stages, ignore cached artifacts"),
):
    """Run the full pipeline: ingest -> transcribe -> scenes -> signals ->
    candidates -> Claude scoring -> render top clips."""
    if preset not in config.PRESETS:
        raise typer.BadParameter(f"unknown preset '{preset}'")

    status = console.status("starting…")
    status.start()

    def progress(stage: str, pct: int) -> None:
        status.update(f"[{pct:3d}%] {stage}…")

    result = run_analysis(video, preset, rights, fast=fast, no_llm=no_llm,
                          force=force, focus_hint=focus, progress=progress)
    status.stop()

    meta = result.meta
    console.print(f"[bold]AutoClip[/] video_id={result.lib.video_id} preset={preset}")
    console.print(f"  {meta.width}x{meta.height} {meta.duration:.0f}s | "
                  f"{len(result.transcript.segments)} transcript segments | "
                  f"{len(result.candidates.candidates)} candidates")
    if result.llm_fallback:
        console.print("  [yellow]signal-only scores (Claude skipped or unavailable)[/]")

    if not result.verdicts:
        console.print("[red]No candidate moments found — video may be too "
                      "short or too uniform.[/]")
        raise typer.Exit(1)

    by_id = {c.id: c for c in result.candidates.candidates}
    ranked = select_clips(result.verdicts, preset, profile=result.profile)
    if top:
        ranked = ranked[:top]

    table = Table(title=f"Top {len(ranked)} clips — {meta.title}")
    for col in ("#", "time", "len", "score", "type", "hook", "reason"):
        table.add_column(col)
    for i, v in enumerate(ranked, 1):
        c = by_id[v.id]
        start, end = apply_trim(c, v, meta.duration)
        table.add_row(str(i), f"{_fmt(start)}-{_fmt(end)}",
                      f"{end - start:.0f}s", f"{v.score:.1f}",
                      v.clip_type, v.hook or "—", v.reason or "—")
    console.print(table)

    if no_render:
        console.print("--no-render: stopping after scoring.")
        raise typer.Exit()

    from .schemas import Signals
    signals = Signals.model_validate(result.lib.read_json(result.lib.signals))

    console.print("rendering…")
    for i, v in enumerate(ranked, 1):
        c = by_id[v.id]
        start, end = apply_trim(c, v, meta.duration)
        try:
            crop_x = render.subject_crop_offset(signals, meta, start, end)
            path = render.render_clip(result.lib, meta, result.transcript,
                                      v, start, end, i, crop_x_offset=crop_x)
            console.print(f"  [green]rendered[/] {path}")
        except ingest.RightsError as e:
            console.print(f"  [red]blocked:[/] {e}")
            break

    console.print(f"\n[bold]Done.[/] Library: {result.lib.root}")


@app.command()
def presets():
    """List available presets and their signal weights."""
    for name, p in config.PRESETS.items():
        console.print(f"[bold]{name}[/] (top {p.top_n}): {p.weights}")


if __name__ == "__main__":
    app()
