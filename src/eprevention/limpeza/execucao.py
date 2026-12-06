"""Execucao da limpeza: um paciente por vez, uma sequencia por vez.

Cada sequencia gera seus Parquet em `saida_processado/track<N>/Px/<seq>/` e
um registro no `manifesto.json`. O manifesto e a fonte da retomada: sequencia
marcada como concluida e com todos os arquivos presentes nao e refeita.

Antes de cada paciente o codigo confere o espaco livre e aborta com mensagem
em portugues se o disco estiver abaixo do minimo configurado.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from eprevention.limpeza.agregacao import resumir_sinal
from eprevention.limpeza.comum import escrever_parquet_atomico, espaco_livre_gb
from eprevention.limpeza.frequencia_cardiaca import resumir_frequencia_cardiaca
from eprevention.limpeza.rotulos import montar_rotulos
from eprevention.utilitarios.caminhos import ConfiguracaoDeCaminhos
from eprevention.utilitarios.config import ParametrosGerais

REGISTRO = logging.getLogger(__name__)

ARQUIVOS_DE_SAIDA = (
    "aceleracao_1min.parquet",
    "giroscopio_1min.parquet",
    "frequencia_cardiaca_1min.parquet",
    "frequencia_cardiaca_5min.parquet",
    "sono.parquet",
    "passos.parquet",
)


class ErroDeLimpeza(RuntimeError):
    """Erro de limpeza com mensagem em portugues."""


class EspacoInsuficiente(ErroDeLimpeza):
    """Disco abaixo do minimo exigido antes de comecar um paciente."""


def pasta_track(track: int, caminhos: ConfiguracaoDeCaminhos) -> Path:
    """Devolve a pasta dos dados brutos da track pedida."""
    return caminhos.track1_bruto if track == 1 else caminhos.track2_bruto


def pasta_anotacoes(track: int, caminhos: ConfiguracaoDeCaminhos) -> Path:
    """Devolve a pasta das anotacoes oficiais (nome usa `track_` com underscore)."""
    return caminhos.anotacoes / f"track_{track}"


def listar_pacientes(bruto: Path) -> list[str]:
    """Lista as pastas de paciente da track, em ordem."""
    pacientes = sorted(pasta.name for pasta in bruto.glob("P*") if pasta.is_dir())
    if not pacientes:
        raise ErroDeLimpeza(f"Nenhuma pasta de paciente encontrada em {bruto}.")
    return pacientes


def listar_sequencias(bruto_paciente: Path) -> list[str]:
    """Lista as sequencias (train_N, val_N, test_N) de um paciente."""
    return sorted(pasta.name for pasta in bruto_paciente.iterdir() if pasta.is_dir())


def localizar_sono(bruto: Path, paciente: str, sequencia: str) -> Path:
    """Devolve o `sleep.parquet` de uma sequencia, nas duas tracks.

    A track 1 guarda o sono fora da sequencia (`sleep_files/Px/<seq>/`); a track 2
    guarda dentro da propria sequencia (`Px/<seq>/`). Devolve o primeiro caminho
    que existir; se nenhum existir, devolve o da track 1, para o manifesto
    registrar `arquivo_encontrado: False` em vez de inventar dados.
    """
    candidatos = (
        bruto / "sleep_files" / paciente / sequencia / "sleep.parquet",
        bruto / paciente / sequencia / "sleep.parquet",
    )
    for caminho in candidatos:
        if caminho.is_file():
            return caminho
    return candidatos[0]


def carregar_manifesto(arquivo: Path) -> dict[str, Any]:
    """Le o manifesto; devolve um manifesto vazio se o arquivo nao existir."""
    if not arquivo.is_file():
        return {"versao": 1, "sequencias": {}}
    with arquivo.open("r", encoding="utf-8") as manipulador:
        return json.load(manipulador)


def salvar_manifesto(manifesto: dict[str, Any], arquivo: Path) -> None:
    """Grava o manifesto de forma atomica."""
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_suffix(".json.parcial")
    temporario.write_text(json.dumps(manifesto, indent=2, ensure_ascii=False), encoding="utf-8")
    temporario.replace(arquivo)


def sequencia_concluida(destino: Path, registro: dict[str, Any] | None) -> bool:
    """Diz se a sequencia ja foi processada e continua com todos os arquivos."""
    if not registro or registro.get("estado") != "concluida":
        return False
    esperados = list(ARQUIVOS_DE_SAIDA) + [str(registro.get("arquivo_rotulos", ""))]
    return all((destino / nome).is_file() for nome in esperados if nome)


def _exigir_espaco(caminho: Path, minimo_gb: float) -> None:
    """Aborta se o espaco livre estiver abaixo do minimo configurado."""
    livre = espaco_livre_gb(caminho)
    if livre < minimo_gb:
        raise EspacoInsuficiente(
            f"Espaco livre de {livre:.2f} GB em {caminho} e menor que o minimo de "
            f"{minimo_gb:.2f} GB. Libere espaco e rode de novo: a limpeza retoma do manifesto."
        )


def copiar_tabela(origem: Path, destino: Path, parametros: ParametrosGerais) -> int:
    """Copia um Parquet pequeno (sono, passos) sem alterar valores."""
    if not origem.is_file():
        return 0
    tabela = pq.read_table(origem)
    escrever_parquet_atomico(
        tabela,
        destino,
        compressao=parametros.parquet.compressao,
        versao=parametros.parquet.versao_formato,
    )
    return tabela.num_rows


def processar_sequencia(
    bruto: Path,
    sono: Path,
    anotacoes: Path,
    destino: Path,
    parametros: ParametrosGerais,
) -> dict[str, Any]:
    """Processa uma sequencia e devolve o registro para o manifesto.

    Entradas: pastas da sequencia (dados brutos, sono, anotacoes) e o destino.
    Saidas: dicionario com contagens e listas de conferencia.
    """
    destino.mkdir(parents=True, exist_ok=True)
    testar = bruto.name.startswith("test_")
    limpeza = parametros.limpeza
    faixa = limpeza.faixa_valida
    largura_curta = float(parametros.resolucao.janela_aceleracao_segundos)
    largura_longa = float(parametros.resolucao.janela_frequencia_cardiaca_segundos)

    registro: dict[str, Any] = {"estado": "em_andamento", "teste": testar}

    aceleracao, resumo_aceleracao = resumir_sinal(
        bruto / "linacc.parquet",
        largura_curta,
        faixa.aceleracao,
        limpeza.limites_suspeita_escala.aceleracao,
        limpeza.tamanho_lote,
    )
    escrever_parquet_atomico(
        aceleracao,
        destino / "aceleracao_1min.parquet",
        parametros.parquet.compressao,
        parametros.parquet.versao_formato,
    )
    REGISTRO.info("aceleracao: %s janelas", resumo_aceleracao["janelas"])

    giroscopio, resumo_giroscopio = resumir_sinal(
        bruto / "gyr.parquet",
        largura_curta,
        faixa.giroscopio,
        limpeza.limites_suspeita_escala.giroscopio,
        limpeza.tamanho_lote,
    )
    escrever_parquet_atomico(
        giroscopio,
        destino / "giroscopio_1min.parquet",
        parametros.parquet.compressao,
        parametros.parquet.versao_formato,
    )
    REGISTRO.info("giroscopio: %s janelas", resumo_giroscopio["janelas"])

    lomb = limpeza.lomb
    frequencias = np.array(lomb.frequencias(), dtype=np.float64)
    curta, longa, resumo_fc = resumir_frequencia_cardiaca(
        bruto / "hrm.parquet",
        largura_curta,
        largura_longa,
        faixa.rr_minimo_ms,
        faixa.rr_maximo_ms,
        faixa.frequencia_cardiaca_minima,
        faixa.frequencia_cardiaca_maxima,
        limpeza.minimo_rr_por_janela,
        frequencias,
        lomb.n_frequencias_oficial,
        limpeza.tamanho_lote,
    )
    escrever_parquet_atomico(
        curta,
        destino / "frequencia_cardiaca_1min.parquet",
        parametros.parquet.compressao,
        parametros.parquet.versao_formato,
    )
    escrever_parquet_atomico(
        longa,
        destino / "frequencia_cardiaca_5min.parquet",
        parametros.parquet.compressao,
        parametros.parquet.versao_formato,
    )
    REGISTRO.info("frequencia cardiaca: %s janelas de 5 min", resumo_fc["janelas_5min"])

    linhas_sono = copiar_tabela(sono, destino / "sono.parquet", parametros)
    linhas_passos = copiar_tabela(bruto / "step.parquet", destino / "passos.parquet", parametros)

    dias_com_dados = set(int(dia) for dia in np.unique(aceleracao.column("day_index").to_numpy()))
    dias_com_dados |= set(int(dia) for dia in np.unique(curta.column("day_index").to_numpy()))
    rotulos, resumo_rotulos = montar_rotulos(anotacoes, dias_com_dados, testar)
    arquivo_rotulos = str(resumo_rotulos["arquivo_destino"])
    escrever_parquet_atomico(
        rotulos,
        destino / arquivo_rotulos,
        parametros.parquet.compressao,
        parametros.parquet.versao_formato,
    )

    registro.update(
        {
            "estado": "concluida",
            "arquivo_rotulos": arquivo_rotulos,
            "aceleracao": resumo_aceleracao,
            "giroscopio": resumo_giroscopio,
            "frequencia_cardiaca": resumo_fc,
            "sono": {
                "segmentos": linhas_sono,
                "arquivo_encontrado": linhas_sono > 0,
                "local": "sleep_files" if "sleep_files" in sono.parts else "sequencia",
            },
            "passos": {"segmentos": linhas_passos},
            "rotulos": resumo_rotulos,
            "concluida_em": datetime.now(UTC).isoformat(timespec="seconds"),
        }
    )
    registro["dias_suspeitos"] = {
        "aceleracao": resumo_aceleracao["dias_suspeitos"],
        "giroscopio": resumo_giroscopio["dias_suspeitos"],
    }
    return registro


def executar_limpeza(
    parametros: ParametrosGerais,
    caminhos: ConfiguracaoDeCaminhos,
    track: int,
    pacientes: list[str] | None = None,
    refazer: bool = False,
) -> dict[str, Any]:
    """Roda a limpeza da track inteira (ou de alguns pacientes), com retomada.

    Entradas: parametros, caminhos, track, lista opcional de pacientes e
    `refazer` (ignorar o manifesto e processar tudo de novo).
    Saidas: manifesto atualizado.
    """
    bruto = pasta_track(track, caminhos)
    anotacoes = pasta_anotacoes(track, caminhos)
    saida = caminhos.saida_processado / f"track{track}"
    if not bruto.is_dir():
        raise ErroDeLimpeza(f"A pasta dos dados brutos da track {track} nao existe: {bruto}")
    if not anotacoes.is_dir():
        raise ErroDeLimpeza(f"A pasta das anotacoes da track {track} nao existe: {anotacoes}")

    saida.mkdir(parents=True, exist_ok=True)
    arquivo_manifesto = saida / "manifesto.json"
    manifesto = carregar_manifesto(arquivo_manifesto)
    manifesto.setdefault("sequencias", {})
    manifesto["track"] = track
    manifesto["atualizado_em"] = datetime.now(UTC).isoformat(timespec="seconds")

    selecionados = pacientes or listar_pacientes(bruto)
    total = len(selecionados)
    for posicao, paciente in enumerate(selecionados, start=1):
        _exigir_espaco(saida, parametros.limpeza.espaco_minimo_livre_gb)
        REGISTRO.info("paciente %s (%s/%s)", paciente, posicao, total)
        bruto_paciente = bruto / paciente
        if not bruto_paciente.is_dir():
            raise ErroDeLimpeza(f"Paciente {paciente} nao encontrado em {bruto}.")

        for sequencia in listar_sequencias(bruto_paciente):
            chave = f"{paciente}/{sequencia}"
            destino = saida / paciente / sequencia
            registro = manifesto["sequencias"].get(chave)
            if not refazer and sequencia_concluida(destino, registro):
                REGISTRO.info("%s: ja concluida, pulando", chave)
                continue

            REGISTRO.info("%s: processando", chave)
            try:
                novo = processar_sequencia(
                    bruto_paciente / sequencia,
                    localizar_sono(bruto, paciente, sequencia),
                    anotacoes / paciente / sequencia / "relapses.csv",
                    destino,
                    parametros,
                )
            except Exception as erro:  # noqa: BLE001 - registra e interrompe com contexto
                manifesto["sequencias"][chave] = {
                    **(registro or {}),
                    "estado": "falhou",
                    "erro": f"{type(erro).__name__}: {erro}",
                }
                manifesto["atualizado_em"] = datetime.now(UTC).isoformat(timespec="seconds")
                salvar_manifesto(manifesto, arquivo_manifesto)
                raise
            manifesto["sequencias"][chave] = novo
            manifesto["atualizado_em"] = datetime.now(UTC).isoformat(timespec="seconds")
            salvar_manifesto(manifesto, arquivo_manifesto)

    return manifesto


def descrever_pendentes(manifesto: dict[str, Any], total_sequencias: int) -> str:
    """Monta um texto curto com o estado da limpeza."""
    concluidas = sum(
        1 for registro in manifesto["sequencias"].values() if registro.get("estado") == "concluida"
    )
    return f"{concluidas} de {total_sequencias} sequencias concluidas"


def tabela_vazia_com_esquema(tabela: pa.Table) -> bool:
    """Diz se uma tabela tem apenas o esquema, sem linhas."""
    return tabela.num_rows == 0
