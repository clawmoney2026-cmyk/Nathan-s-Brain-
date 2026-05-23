"""Interactive CLI — ``nathan`` command.

Two modes:
  • One-shot:    ``nathan "How much dirt for a 40x60 pad cut 3' deep?"``
  • Interactive: ``nathan`` (REPL with /commands)

The whole CLI runs inside a single event loop so the orchestrator's
`ClaudeSDKClient` stays alive across turns — that's how multi-turn memory
works. Don't be tempted to wrap individual `chat()` calls in `asyncio.run`;
each call would spawn a fresh loop and the SDK transport would break.

REPL commands (prefix with ``/``):
  /help       — show this list
  /reset      — clear conversation history
  /trace      — toggle showing which specialist(s) were called
  /quit       — exit (Ctrl-C also works)
"""

from __future__ import annotations

import asyncio
import sys
import textwrap
from typing import Any

import click
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from nathan import __version__
from nathan.config import ensure_dirs
from nathan.orchestrator import Session

console = Console()


def _print_banner() -> None:
    console.print(
        Panel.fit(
            f"[bold cyan]Nathan's Brain[/bold cyan]  v{__version__}\n"
            "Multi-agent AI for the excavation business.\n"
            "[dim]Type /help for commands, Ctrl-C to quit.[/dim]",
            border_style="cyan",
        )
    )


def _print_result(text: str, *, trace: bool, tool_calls: list[tuple[str, dict, str]]) -> None:
    if trace and tool_calls:
        names = ", ".join(name for name, _, _ in tool_calls)
        console.print(f"[dim]→ delegated to: {names}[/dim]")
    if text:
        console.print(Markdown(text))
    else:
        console.print("[dim](no text response)[/dim]")


# `click.prompt` is sync. Running it in a thread-pool executor keeps the
# event loop free for the SDK client's heartbeats. (For our REPL it doesn't
# strictly matter — there's no concurrent work pending while we wait for
# input — but the pattern is the right one.)
async def _prompt_async(prompt_text: str) -> str:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        None,
        lambda: click.prompt(prompt_text, prompt_suffix=" › ", default="", show_default=False),
    )


async def _run_interactive(session: Session, trace: bool) -> None:
    _print_banner()
    while True:
        try:
            user_input = await _prompt_async("\nyou")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]bye.[/dim]")
            return

        user_input = user_input.strip()
        if not user_input:
            continue

        # Slash commands
        if user_input.startswith("/"):
            cmd = user_input[1:].split()[0].lower()
            if cmd in ("quit", "exit"):
                console.print("[dim]bye.[/dim]")
                return
            if cmd == "help":
                console.print(textwrap.dedent("""
                    Commands:
                      /help     show this help
                      /reset    clear conversation history
                      /trace    toggle showing which specialist(s) were called
                      /quit     exit
                """).strip())
                continue
            if cmd == "reset":
                await session.reset()
                console.print("[dim]history cleared.[/dim]")
                continue
            if cmd == "trace":
                trace = not trace
                console.print(f"[dim]trace {'on' if trace else 'off'}.[/dim]")
                continue
            console.print(f"[dim]unknown command: /{cmd}[/dim]")
            continue

        # Real query
        with console.status("[dim]thinking...[/dim]", spinner="dots"):
            try:
                result = await session.chat(user_input)
            except Exception as e:  # noqa: BLE001
                console.print(f"[red]error: {type(e).__name__}: {e}[/red]")
                continue

        console.print()
        console.print("[bold green]nathan's brain[/bold green]")
        _print_result(result.text, trace=trace, tool_calls=result.tool_calls)


async def _run_one_shot(user_input: str, trace: bool) -> None:
    session = Session()
    try:
        result = await session.chat(user_input)
        _print_result(result.text, trace=trace, tool_calls=result.tool_calls)
    finally:
        await session.close()


@click.command()
@click.argument("query", nargs=-1)
@click.option("--trace", is_flag=True, help="Show which specialist(s) were delegated to.")
@click.version_option(__version__, prog_name="nathan")
def main(query: tuple[str, ...], trace: bool) -> None:
    """Talk to Nathan's Brain (runs off your Claude Code login — Max plan)."""
    ensure_dirs()

    async def _entry() -> None:
        if query:
            await _run_one_shot(" ".join(query), trace)
            return
        session = Session()
        try:
            await _run_interactive(session, trace)
        finally:
            await session.close()

    try:
        asyncio.run(_entry())
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":  # pragma: no cover
    main()
