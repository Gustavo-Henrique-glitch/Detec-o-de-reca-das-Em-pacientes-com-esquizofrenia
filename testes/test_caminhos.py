"""Testes do carregador de caminhos, usando apenas um `.env` sintetico.

Nenhum teste le o `.env` real do usuario: todas as pastas ficam em `tmp_path`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from eprevention.utilitarios.caminhos import (
    ErroDeCaminho,
    carregar_caminhos,
    conferir_caminhos,
)

VARIAVEIS = (
    "EPREVENTION_RAIZ_DADOS",
    "EPREVENTION_TRACK1_BRUTO",
    "EPREVENTION_TRACK2_BRUTO",
    "EPREVENTION_ANOTACOES",
    "EPREVENTION_SAIDA_PROCESSADO",
)


@pytest.fixture(autouse=True)
def sem_variaveis_do_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove EPREVENTION_* do ambiente para o teste depender so do arquivo."""
    for variavel in VARIAVEIS:
        monkeypatch.delenv(variavel, raising=False)


def _criar_pastas(base: Path) -> dict[str, Path]:
    """Cria pastas sinteticas em `tmp_path` e devolve o mapa variavel -> pasta."""
    pastas: dict[str, Path] = {}
    for indice, variavel in enumerate(VARIAVEIS):
        pasta = base / f"pasta_{indice}"
        pasta.mkdir()
        pastas[variavel] = pasta
    return pastas


def _escrever_env(arquivo: Path, pastas: dict[str, Path], omitir: str | None = None) -> Path:
    """Escreve um `.env` sintetico com as pastas recebidas, opcionalmente sem uma variavel."""
    linhas = [f"{variavel}={caminho}" for variavel, caminho in pastas.items() if variavel != omitir]
    arquivo.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return arquivo


def test_carrega_caminhos_como_path(tmp_path: Path) -> None:
    """Todas as variaveis viram atributos do tipo Path."""
    pastas = _criar_pastas(tmp_path)
    arquivo_env = _escrever_env(tmp_path / ".env", pastas)

    configuracao = carregar_caminhos(arquivo_env)

    assert isinstance(configuracao.track1_bruto, Path)
    assert configuracao.track1_bruto == pastas["EPREVENTION_TRACK1_BRUTO"]
    assert configuracao.saida_processado.is_dir()


def test_erro_quando_env_nao_existe(tmp_path: Path) -> None:
    """Sem `.env`, a mensagem manda copiar o `.env.exemplo`."""
    with pytest.raises(ErroDeCaminho, match=r"\.env\.exemplo"):
        carregar_caminhos(tmp_path / ".env")


def test_erro_quando_variavel_falta(tmp_path: Path) -> None:
    """Variavel ausente no `.env` interrompe com o nome da variavel."""
    pastas = _criar_pastas(tmp_path)
    arquivo_env = _escrever_env(tmp_path / ".env", pastas, omitir="EPREVENTION_TRACK2_BRUTO")

    with pytest.raises(ErroDeCaminho, match="EPREVENTION_TRACK2_BRUTO"):
        carregar_caminhos(arquivo_env)


def test_erro_quando_pasta_nao_existe(tmp_path: Path) -> None:
    """Pasta indicada no `.env` que nao existe interrompe com o nome da variavel."""
    pastas = _criar_pastas(tmp_path)
    pastas["EPREVENTION_ANOTACOES"] = tmp_path / "pasta_inexistente"
    arquivo_env = _escrever_env(tmp_path / ".env", pastas)

    with pytest.raises(ErroDeCaminho, match="EPREVENTION_ANOTACOES"):
        carregar_caminhos(arquivo_env)


def test_conferir_caminhos_relata_ok(tmp_path: Path) -> None:
    """Todas as pastas existentes aparecem como OK."""
    pastas = _criar_pastas(tmp_path)
    arquivo_env = _escrever_env(tmp_path / ".env", pastas)

    resultados = conferir_caminhos(arquivo_env)

    assert len(resultados) == len(VARIAVEIS)
    assert all(resultado.ok for resultado in resultados)


def test_conferir_caminhos_relata_problema_sem_parar(tmp_path: Path) -> None:
    """A verificacao relata todas as variaveis, mesmo com uma pasta faltando."""
    pastas = _criar_pastas(tmp_path)
    pastas["EPREVENTION_TRACK1_BRUTO"] = tmp_path / "pasta_inexistente"
    arquivo_env = _escrever_env(tmp_path / ".env", pastas)

    situacoes = {item.variavel: item.ok for item in conferir_caminhos(arquivo_env)}

    assert situacoes["EPREVENTION_TRACK1_BRUTO"] is False
    assert situacoes["EPREVENTION_RAIZ_DADOS"] is True
