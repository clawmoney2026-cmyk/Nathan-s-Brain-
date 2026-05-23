"""Interactive CLI — ``nathan`` command.

Two modes:
  • One-shot:    ``nathan "How much dirt for a 40x60 pad cut 3' deep?"``
  • Interactive: ``nathan`` (REPL with history + commands)

REPL commands (prefix with ``/``):
  /help       — show this list
  /reset      — clear conversation history
  /trace      — toggle showing which specialist(s) were called
  /quit       — exit (Ctrl-C also works)
"""

from __future__ import annotations

import sys
import textwrap

import click
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from nathan import __version__
from nathan.config import ensure_dirs, require_api_key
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


def _print_result(text: str, *, trace: bool, tool_calls: list) -> None:
    if trace and tool_calls:
        names = ", ".join(name for name, _, _ in tool_calls)
        console.print(f"[dim]→ delegated to: {names}[/dim]")
    if text:
        console.print(Markdown(text))
    else:
        console.print("[dim](no text response)[/dim]")


def _run_interactive(session: Session, trace: bool) -> None:
    _print_banner()
    while True:
        try:
            user_input = click.prompt("\nyou", prompt_suffix=" › ", default="", show_default=False)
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
                session.reset()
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
                result = session.chat(user_input)
            except Exception as e:  # noqa: BLE001
                console.print(f"[red]error: {type(e).__name__}: {e}[/red]")
                continue

        console.print()
        console.print("[bold green]nathan's brain[/bold green]")
        _print_result(result.text, trace=trace, tool_calls=result.tool_calls)


@click.command()
@click.argument("query", nargs=-1)
@click.option("--trace", is_flag=True, help="Show which specialist(s) were delegated to.")
@click.version_option(__version__, prog_name="nathan")
def main(query: tuple[str, ...], trace: bool) -> None:
    """Talk to Nathan's Brain."""
    # Surface missing API key with a friendly message instead of a stack trace.
    try:
        require_api_key()
    except RuntimeError as e:
        console.print(f"[red]{e}[/red]")
        sys.exit(1)

    ensure_dirs()
    session = Session()

    if query:
        user_input = " ".join(query)
        try:
            result = session.chat(user_input)
        except Exception as e:  # noqa: BLE001
            console.print(f"[red]error: {type(e).__name__}: {e}[/red]")
            sys.exit(1)
        _print_result(result.text, trace=trace, tool_calls=result.tool_calls)
        return

    _run_interactive(session, trace)


if __name__ == "__main__":  # pragma: no cover
    main()
