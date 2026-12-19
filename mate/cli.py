"""MATE command-line entry point."""
from __future__ import annotations

import asyncio

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

app = typer.Typer(help="MATE — your local-first digital twin.", no_args_is_help=True)
console = Console()


@app.command()
def serve(
    host: str | None = typer.Option(None, help="Bind address. Defaults to localhost for safety."),
    port: int | None = typer.Option(None, help="HTTP port."),
    reload: bool = typer.Option(False, help="Development reload."),
) -> None:
    """Start MATE's local web interface and API."""
    import uvicorn

    from mate.config import settings

    bind_host = host or settings.mate_host
    bind_port = port or settings.mate_port
    if bind_host not in {"127.0.0.1", "localhost", "::1"}:
        console.print("[bold yellow]Warning:[/] MATE has no login/authentication. Binding beyond localhost exposes it to your network.")
        if not typer.confirm("Continue with network exposure?", default=False):
            raise typer.Exit(1)
    console.print(Panel.fit(f"MATE is starting at [bold cyan]http://{bind_host}:{bind_port}[/]\nLocal-first · approval-gated actions · private memory", title="✳ MATE"))
    uvicorn.run("mate.server.app:app", host=bind_host, port=bind_port, reload=reload, log_level="info")


@app.command()
def companion() -> None:
    """Run the optional Windows system-tray companion and local MATE server."""
    try:
        from mate.companion import run_companion

        run_companion()
    except RuntimeError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc


@app.command("app")
def desktop_app() -> None:
    """Open MATE as a standalone Windows desktop window."""
    try:
        from mate.native_app import run_native_app

        run_native_app()
    except RuntimeError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc


@app.command()
def chat() -> None:
    """Start a terminal chat with Mate."""
    from mate.agent import Agent

    async def loop() -> None:
        agent = Agent()
        session = "terminal"
        console.print(Panel.fit("[bold]MATE[/] · your other mind\nType /exit to leave · /help for commands", border_style="green"))
        try:
            while True:
                text = Prompt.ask("[bold green]you[/]").strip()
                if text.lower() in {"/exit", "/quit"}:
                    break
                if text == "/help":
                    console.print("Try: ‘Help me plan my day’, ‘Remember that ...’, or ‘What can you do?’")
                    continue
                if not text:
                    continue
                with console.status("Mate is thinking…"):
                    result = await agent.run(text, session)
                console.print(f"\n[bold cyan]mate[/]  {result['reply']}\n")
                pending = result.get("pending_approval")
                if pending and typer.confirm(f"Approve {pending['tool']}?", default=False):
                    with console.status("Running approved action…"):
                        outcome = await agent.approve(pending["id"])
                    console.print(f"[dim]{outcome.get('result', outcome.get('message'))}[/]")
                elif pending:
                    agent.reject(pending["id"])
                    console.print("[dim]Action rejected; nothing was run.[/]")
        finally:
            await agent.brain.close()

    try:
        asyncio.run(loop())
    except KeyboardInterrupt:
        pass


@app.command()
def doctor() -> None:
    """Check the Python environment and local Ollama connection."""
    import asyncio

    from mate.brain import Brain
    from mate.config import settings

    console.print("[bold]MATE preflight[/]")
    console.print(f"Backend: {settings.mate_brain_backend}")
    console.print(f"Model: {settings.mate_primary_model}")
    console.print(f"Context target: {settings.mate_num_ctx:,} tokens")

    async def check() -> None:
        brain = Brain()
        result = await brain.health()
        await brain.close()
        if result["ok"]:
            console.print(f"[green]{settings.mate_brain_backend} reachable[/] at {result['host']}")
            models = result.get("models", [])
            if settings.mate_primary_model in models:
                console.print(f"[green]Configured model available:[/] {settings.mate_primary_model}")
            elif models:
                console.print(f"[yellow]Configured model not listed:[/] {settings.mate_primary_model}")
            if settings.mate_brain_backend == "ollama" and settings.mate_fast_model not in models:
                console.print(f"[dim]Optional faster model: ollama pull {settings.mate_fast_model}[/]")
        else:
            console.print(f"[red]{settings.mate_brain_backend} unreachable:[/] {result['error']}")
            if settings.mate_brain_backend == "openjarvis":
                console.print("Start OpenJarvis locally with `jarvis serve --host 127.0.0.1 --port 8010`.")
            else:
                console.print("Start Ollama, then run `ollama pull " + settings.mate_primary_model + "`.")
    asyncio.run(check())


@app.command()
def remember(fact: str, category: str = "general") -> None:
    """Manually store a durable fact in MATE's local memory."""
    from mate.memory.store import store

    fact_id = store.add_fact(fact, category)
    console.print(f"[green]Saved memory #{fact_id}[/] [{category}] {fact}")


if __name__ == "__main__":
    app()
