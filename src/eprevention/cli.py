"""Interface de linha de comando do projeto eprevention.

Comandos disponiveis: `limpar` (limpeza e reducao dos dados brutos),
`verificar` (confere a limpeza e grava o relatorio), `treinar` e `avaliar`
(ainda nao implementados) e `verificar-caminhos` (confere o `.env`).
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer

from eprevention.limpeza.execucao import (
    ErroDeLimpeza,
    EspacoInsuficiente,
    carregar_manifesto,
    descrever_pendentes,
    executar_limpeza,
    listar_pacientes,
    pasta_anotacoes,
    pasta_track,
)
from eprevention.limpeza.verificacao import salvar_resumo
from eprevention.limpeza.verificacao import verificar as verificar_limpeza
from eprevention.utilitarios.caminhos import carregar_caminhos, conferir_caminhos
from eprevention.utilitarios.config import carregar_parametros

app = typer.Typer(
    name="eprevention",
    help="Ferramentas do projeto de deteccao de recaida (base e-Prevention).",
    no_args_is_help=True,
)

Track = Annotated[int, typer.Option(min=1, max=2, help="Track da base: 1 ou 2.")]
Paciente = Annotated[
    list[str] | None,
    typer.Option("--paciente", "-p", help="Processa apenas estes pacientes (pode repetir)."),
]
Refazer = Annotated[bool, typer.Option("--refazer", help="Ignora o manifesto e refaz tudo.")]


@app.callback()
def principal() -> None:
    """Configura o registro de mensagens de todas as tarefas."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def _configurar_log_em_arquivo(saida: Path) -> Path:
    """Cria a pasta de logs e passa a registrar tambem em arquivo."""
    pasta = saida / "logs"
    pasta.mkdir(parents=True, exist_ok=True)
    carimbo = datetime.now().strftime("%Y%m%d-%H%M%S")
    arquivo = pasta / f"limpeza_{carimbo}.log"
    manipulador = logging.FileHandler(arquivo, encoding="utf-8")
    manipulador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(manipulador)
    return arquivo


@app.command()
def limpar(
    track: Track = 1,
    paciente: Paciente = None,
    refazer: Refazer = False,
) -> None:
    """Limpa e reduz os dados brutos da track escolhida (um paciente por vez)."""
    parametros = carregar_parametros()
    caminhos = carregar_caminhos()
    saida = caminhos.saida_processado / f"track{track}"
    arquivo_log = _configurar_log_em_arquivo(saida)
    logging.info("registro em arquivo: %s", arquivo_log)

    try:
        manifesto = executar_limpeza(
            parametros, caminhos, track, pacientes=paciente or None, refazer=refazer
        )
    except EspacoInsuficiente as erro:
        typer.echo(f"PARADO: {erro}", err=True)
        raise typer.Exit(code=2) from erro
    except ErroDeLimpeza as erro:
        typer.echo(f"ERRO: {erro}", err=True)
        raise typer.Exit(code=1) from erro

    bruto = pasta_track(track, caminhos)
    total = sum(
        len([p for p in (bruto / nome).iterdir() if p.is_dir()]) for nome in listar_pacientes(bruto)
    )
    typer.echo(f"Limpeza da track {track}: {descrever_pendentes(manifesto, total)}.")
    typer.echo(f"Manifesto: {saida / 'manifesto.json'}")
    typer.echo(f"Log: {arquivo_log}")


@app.command("verificar")
def verificar_comando(
    track: Track = 1,
    paciente: Annotated[
        str | None,
        typer.Option("--paciente", "-p", help="Paciente usado na recomputacao independente."),
    ] = None,
) -> None:
    """Confere a limpeza ja feita e grava o relatorio (nao apaga nada)."""
    parametros = carregar_parametros()
    caminhos = carregar_caminhos()
    bruto = pasta_track(track, caminhos)
    anotacoes = pasta_anotacoes(track, caminhos)
    saida = caminhos.saida_processado / f"track{track}"
    manifesto = carregar_manifesto(saida / "manifesto.json")
    if not manifesto.get("sequencias"):
        typer.echo("Nada para verificar: o manifesto esta vazio.", err=True)
        raise typer.Exit(code=1)

    relatorio = verificar_limpeza(saida, bruto, anotacoes, manifesto, parametros, paciente)
    salvar_resumo(relatorio, saida)
    falhas = sum(1 for item in relatorio.conferencias if not item.ok)
    typer.echo(f"Conferencias: {len(relatorio.conferencias)}; falhas: {falhas}.")
    typer.echo(f"Relatorio: {saida / 'relatorio_verificacao.md'}")
    if relatorio.tudo_ok:
        typer.echo(f"Seguro apagar: {saida / 'SEGURO_APAGAR.txt'}")
    else:
        typer.echo("HA FALHAS: o arquivo SEGURO_APAGAR.txt nao foi gerado.", err=True)
        raise typer.Exit(code=1)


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
