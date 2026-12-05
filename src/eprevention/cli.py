"""Interface de linha de comando do projeto eprevention.

Comandos disponiveis: `limpar`, `treinar`, `avaliar` (por enquanto apenas avisam
que ainda nao estao implementados) e `verificar-caminhos` (confere o `.env`).
"""

from __future__ import annotations

import logging
from typing import Annotated

import typer

from eprevention.utilitarios.caminhos import conferir_caminhos

app = typer.Typer(
    name="eprevention",
    help="Ferramentas do projeto de deteccao de recaida (base e-Prevention).",
    no_args_is_help=True,
)

Track = Annotated[int, typer.Option(min=1, max=2, help="Track da base: 1 ou 2.")]


@app.callback()
def principal() -> None:
    """Configura o registro de mensagens de todas as tarefas."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@app.command()
def limpar(track: Track = 1) -> None:
    """Limpa e reduz os dados brutos da track escolhida (ainda nao implementado)."""
    logging.info("limpar (track %s): ainda nao implementado.", track)
    typer.echo(f"limpar (track {track}): ainda nao implementado.")


@app.command()
def treinar(track: Track = 1) -> None:
    """Treina os modelos de deteccao de anomalia (ainda nao implementado)."""
    logging.info("treinar (track %s): ainda nao implementado.", track)
    typer.echo(f"treinar (track {track}): ainda nao implementado.")


@app.command()
def avaliar(track: Track = 1) -> None:
    """Avalia os modelos conforme o protocolo oficial (ainda nao implementado)."""
    logging.info("avaliar (track %s): ainda nao implementado.", track)
    typer.echo(f"avaliar (track {track}): ainda nao implementado.")


@app.command("verificar-caminhos")
def verificar_caminhos() -> None:
    """Confere apenas se cada pasta do `.env` existe (nao le nem lista dados)."""
    resultados = conferir_caminhos()
    for resultado in resultados:
        marca = "OK   " if resultado.ok else "FALHA"
        alvo = f" ({resultado.valor})" if resultado.valor else ""
        typer.echo(f"{marca} {resultado.variavel}{alvo}: {resultado.detalhe}")
    if not all(resultado.ok for resultado in resultados):
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
