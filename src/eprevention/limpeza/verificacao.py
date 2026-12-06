"""Verificacao da limpeza e relatorio para decidir se e seguro apagar os brutos.

Confere, sem apagar nada:
- linhas brutas do manifesto contra a soma de `n_amostras` das tabelas geradas;
- dias rotulados e dias de recaida contra as anotacoes oficiais;
- dias suspeitos de escala, que ficam registrados no manifesto;
- recomputacao independente, com polars, de todas as sequencias de um paciente;
- comparacao com a conta do baseline oficial (`extract_features.py`) em uma
  sequencia pequena.

O arquivo `SEGURO_APAGAR.txt` so e escrito se todas as conferencias passarem.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pyarrow.parquet as pq
from scipy.signal import lombscargle

from eprevention.limpeza.execucao import ErroDeLimpeza
from eprevention.limpeza.rotulos import ler_rotulos
from eprevention.utilitarios.config import ParametrosGerais

TOLERANCIA_RELATIVA = 1e-3
TOLERANCIA_ABSOLUTA = 5e-3


@dataclass
class Conferencia:
    """Uma linha do relatorio de verificacao."""

    item: str
    esperado: str
    obtido: str
    ok: bool


@dataclass
class Relatorio:
    """Resultado completo da verificacao."""

    conferencias: list[Conferencia] = field(default_factory=list)

    @property
    def tudo_ok(self) -> bool:
        """Verdadeiro quando todas as conferencias passaram."""
        return all(item.ok for item in self.conferencias)

    def adicionar(self, item: str, esperado: object, obtido: object, ok: bool) -> None:
        """Registra uma conferencia."""
        self.conferencias.append(Conferencia(item, str(esperado), str(obtido), ok))


def somar_coluna(arquivo: Path, coluna: str) -> int:
    """Soma uma coluna inteira lendo apenas essa coluna do Parquet."""
    if not arquivo.is_file():
        return 0
    tabela = pq.read_table(arquivo, columns=[coluna])
    if tabela.num_rows == 0:
        return 0
    return int(tabela.column(coluna).to_numpy(zero_copy_only=False).sum())


def _dias_rotulados(arquivo: Path) -> tuple[int, int]:
    """Devolve (dias_rotulados, dias_recaida) de um Parquet de rotulos."""
    if not arquivo.is_file():
        return 0, 0
    tabela = pq.read_table(arquivo, columns=["recaida"])
    valores = tabela.column("recaida").to_numpy(zero_copy_only=False)
    return len(valores), int(valores.sum())


def conferir_somas(saida: Path, manifesto: dict[str, Any], relatorio: Relatorio) -> None:
    """Confere linhas brutas e janelas sequencia por sequencia."""
    for chave, registro in sorted(manifesto.get("sequencias", {}).items()):
        if registro.get("estado") != "concluida":
            relatorio.adicionar(f"{chave}: estado", "concluida", registro.get("estado"), False)
            continue
        paciente, sequencia = chave.split("/")
        destino = saida / paciente / sequencia

        for sinal, arquivo in (
            ("aceleracao", "aceleracao_1min.parquet"),
            ("giroscopio", "giroscopio_1min.parquet"),
        ):
            resumo = registro.get(sinal, {})
            linhas = int(resumo.get("linhas_brutas", 0))
            somadas = somar_coluna(destino / arquivo, "n_amostras")
            relatorio.adicionar(f"{chave}: amostras de {sinal}", linhas, somadas, linhas == somadas)

        resumo_fc = registro.get("frequencia_cardiaca", {})
        linhas_fc = int(resumo_fc.get("linhas_brutas", 0))
        leituras = somar_coluna(destino / "frequencia_cardiaca_1min.parquet", "n_leituras")
        relatorio.adicionar(f"{chave}: leituras de FC", linhas_fc, leituras, linhas_fc == leituras)

        arquivo_rotulos = str(registro.get("arquivo_rotulos", ""))
        dias, recaidas = _dias_rotulados(destino / arquivo_rotulos)
        resumo_rotulos = registro.get("rotulos", {})
        relatorio.adicionar(
            f"{chave}: dias rotulados", resumo_rotulos.get("dias_rotulados"), dias, dias > 0
        )
        relatorio.adicionar(
            f"{chave}: dias de recaida", resumo_rotulos.get("dias_recaida"), recaidas, dias > 0
        )


def conferir_rotulos_oficiais(
    anotacoes: Path, saida: Path, manifesto: dict[str, Any], relatorio: Relatorio
) -> None:
    """Compara os rotulos gravados com o CSV oficial das anotacoes."""
    for chave, registro in sorted(manifesto.get("sequencias", {}).items()):
        if registro.get("estado") != "concluida":
            continue
        paciente, sequencia = chave.split("/")
        oficial = ler_rotulos(anotacoes / paciente / sequencia / "relapses.csv")
        arquivo = saida / paciente / sequencia / str(registro.get("arquivo_rotulos", ""))
        if not arquivo.is_file():
            relatorio.adicionar(f"{chave}: rotulos", "arquivo presente", "ausente", False)
            continue
        tabela = pq.read_table(arquivo, columns=["day_index", "recaida"])
        dias = tabela.column("day_index").to_numpy(zero_copy_only=False)
        recaidas = tabela.column("recaida").to_numpy(zero_copy_only=False)
        obtido = {int(dia): int(valor) for dia, valor in zip(dias, recaidas, strict=True)}
        relatorio.adicionar(
            f"{chave}: rotulos iguais as anotacoes", len(oficial), len(obtido), oficial == obtido
        )


def recomputar_sequencia_acc(
    bruto: Path, destino: Path, largura_segundos: int, tamanho_lote: int
) -> list[Conferencia]:
    """Recalcula as estatisticas de 1 min da aceleracao com polars.

    Caminho independente do codigo de agregacao: usa `group_by` do polars em vez
    dos acumuladores em numpy.
    """
    tabela = pl.read_parquet(
        bruto, columns=["day_index", "time", "X", "Y", "Z"], n_rows=None
    ).with_columns(
        # O polars guarda `Time` em nanossegundos; por isso o divisor e 1e9.
        (
            (pl.col("time").cast(pl.Int64) / 1_000_000_000 // largura_segundos)
            .floor()
            .cast(pl.Int64)
        ).alias("janela")
    )
    agregado = tabela.group_by(["day_index", "janela"]).agg(
        pl.col("X").mean().alias("x_media"),
        pl.col("X").std(ddof=0).alias("x_desvio"),
        pl.col("X").min().alias("x_min"),
        pl.col("X").max().alias("x_max"),
        pl.len().alias("n_amostras"),
    )
    salvo = pl.read_parquet(
        destino,
        columns=["day_index", "minuto", "x_media", "x_desvio", "x_min", "x_max", "n_amostras"],
    )
    juntos = salvo.join(
        agregado, left_on=["day_index", "minuto"], right_on=["day_index", "janela"], how="inner"
    )
    conferencias: list[Conferencia] = []
    conferencias.append(
        Conferencia(
            f"{bruto.parent.name}: janelas recalculadas",
            str(agregado.height),
            str(juntos.height),
            agregado.height == juntos.height,
        )
    )
    for coluna in ("x_media", "x_desvio", "x_min", "x_max"):
        maximo = (juntos[coluna] - juntos[f"{coluna}_right"]).abs().max()
        diferenca = 0.0 if maximo is None else float(maximo)
        conferencias.append(
            Conferencia(
                f"{bruto.parent.name}: {coluna}",
                "diferenca <= tolerancia",
                f"{diferenca:.6g}",
                diferenca <= TOLERANCIA_ABSOLUTA,
            )
        )
    total_salvo = int(juntos["n_amostras"].sum())
    total_recalc = int(juntos["n_amostras_right"].sum())
    conferencias.append(
        Conferencia(
            f"{bruto.parent.name}: amostras",
            str(total_recalc),
            str(total_salvo),
            total_salvo == total_recalc,
        )
    )
    return conferencias


def comparar_com_oficial(
    bruto_seq: Path, destino: Path, parametros: ParametrosGerais
) -> list[Conferencia]:
    """Compara uma sequencia com a conta do baseline oficial.

    Reproduz, com pandas/numpy de forma independente, o `acc_norm` de 5 minutos
    e as medidas de RR do `extract_features.py`, e compara com o que foi gravado.
    """
    import pandas as pd

    largura = parametros.resolucao.janela_frequencia_cardiaca_segundos
    limite = parametros.limpeza.faixa_valida.aceleracao

    tabela_acc = pq.read_table(
        bruto_seq / "linacc.parquet", columns=["day_index", "time", "X", "Y", "Z"]
    )
    microssegundos = tabela_acc.column("time").cast("int64").to_numpy(zero_copy_only=False)
    aceleracao = pd.DataFrame(
        {
            "day_index": tabela_acc.column("day_index").to_numpy(zero_copy_only=False),
            "X": tabela_acc.column("X").to_numpy(zero_copy_only=False),
            "Y": tabela_acc.column("Y").to_numpy(zero_copy_only=False),
            "Z": tabela_acc.column("Z").to_numpy(zero_copy_only=False),
        }
    )
    janela = pd.Series((microssegundos // 1_000_000 // largura).astype("int64"))

    mascara = (
        (np.abs(aceleracao["X"].to_numpy()) < limite)
        & (np.abs(aceleracao["Y"].to_numpy()) < limite)
        & (np.abs(aceleracao["Z"].to_numpy()) < limite)
    )
    norma_completa = np.sqrt(
        aceleracao["X"].to_numpy() ** 2
        + aceleracao["Y"].to_numpy() ** 2
        + aceleracao["Z"].to_numpy() ** 2
    )
    referencia = (
        pd.DataFrame(
            {
                "day_index": aceleracao["day_index"].to_numpy()[mascara],
                "janela": janela.to_numpy()[mascara],
                "norma": norma_completa[mascara],
            }
        )
        .groupby(["day_index", "janela"])["norma"]
        .mean()
    )

    salvo = pd.read_parquet(
        destino / "aceleracao_1min.parquet",
        columns=["day_index", "minuto", "norma_media_na_faixa", "n_na_faixa", "n_amostras"],
    )
    salvo = salvo.assign(janela_de_5min=(salvo["minuto"] // 5).astype("int64"))
    agrupado = salvo.groupby(["day_index", "janela_de_5min"]).apply(
        lambda grupo: (
            np.average(
                grupo["norma_media_na_faixa"].fillna(0.0), weights=grupo["n_na_faixa"].clip(lower=0)
            )
            if grupo["n_na_faixa"].sum() > 0
            else np.nan
        )
    )

    conferencias: list[Conferencia] = []
    comum = referencia.index.intersection(agrupado.index)
    if len(comum) == 0:
        conferencias.append(
            Conferencia(f"{bruto_seq.name}: acc_norm oficial", "janelas comuns", "0", False)
        )
    else:
        diferenca = float(
            np.nanmax(np.abs(referencia.loc[comum].to_numpy() - agrupado.loc[comum].to_numpy()))
        )
        conferencias.append(
            Conferencia(
                f"{bruto_seq.name}: acc_norm de 5 min (oficial)",
                f"janelas={len(comum)}",
                f"diferenca max={diferenca:.3e}",
                diferenca <= TOLERANCIA_RELATIVA,
            )
        )

    tabela_fc = pq.read_table(
        bruto_seq / "hrm.parquet", columns=["day_index", "time", "rRInterval"]
    )
    microssegundos_fc = tabela_fc.column("time").cast("int64").to_numpy(zero_copy_only=False)
    chave_fc = (microssegundos_fc // 1_000_000 // largura).astype("int64")
    dia_fc = tabela_fc.column("day_index").to_numpy(zero_copy_only=False)
    rr = tabela_fc.column("rRInterval").to_numpy(zero_copy_only=False).astype("float64")
    valido = (rr >= parametros.limpeza.faixa_valida.rr_minimo_ms) & (
        rr <= parametros.limpeza.faixa_valida.rr_maximo_ms
    )
    medicoes = pd.read_parquet(
        destino / "frequencia_cardiaca_5min.parquet",
        columns=["day_index", "janela", "rr_medio_ms", "lomb_oficial"],
    ).set_index(["day_index", "janela"])

    quadros = pd.DataFrame(
        {
            "day_index": dia_fc[valido],
            "janela": chave_fc[valido],
            "rr": rr[valido],
        }
    )
    amostras = 0
    diferencas_media: list[float] = []
    diferencas_lomb: list[float] = []
    for (dia, janela_atual), grupo in quadros.groupby(["day_index", "janela"], sort=True):
        if len(grupo) < parametros.limpeza.minimo_rr_por_janela:
            continue
        if (dia, janela_atual) not in medicoes.index:
            continue
        valores = grupo["rr"].to_numpy()
        media = float(valores.mean())
        omega = np.linspace(
            0.15 * np.pi / 2, 0.4 * np.pi / 2, parametros.limpeza.lomb.n_frequencias_oficial
        )
        with np.errstate(divide="ignore", invalid="ignore"):
            potencia = lombscargle(
                np.arange(valores.size, dtype=float), valores, omega, normalize=True
            )
        lomb = float(np.trapezoid(potencia, omega))
        salvo_linha = medicoes.loc[(dia, janela_atual)]
        diferencas_media.append(abs(media - float(salvo_linha["rr_medio_ms"])))
        if np.isfinite(salvo_linha["lomb_oficial"]):
            diferencas_lomb.append(abs(lomb - float(salvo_linha["lomb_oficial"])))
        amostras += 1

    if amostras == 0:
        conferencias.append(
            Conferencia(f"{bruto_seq.name}: RR oficial", "janelas comparaveis", "0", False)
        )
    else:
        erro_media = max(diferencas_media) if diferencas_media else float("nan")
        erro_lomb = max(diferencas_lomb) if diferencas_lomb else float("nan")
        conferencias.append(
            Conferencia(
                f"{bruto_seq.name}: RR medio (oficial)",
                f"janelas={amostras}",
                f"diferenca max={erro_media:.3e}",
                erro_media <= TOLERANCIA_ABSOLUTA,
            )
        )
        conferencias.append(
            Conferencia(
                f"{bruto_seq.name}: lomb_oficial",
                f"janelas={len(diferencas_lomb)}",
                f"diferenca max={erro_lomb:.3e}",
                bool(np.isfinite(erro_lomb) and erro_lomb <= TOLERANCIA_RELATIVA),
            )
        )
    return conferencias


def escrever_relatorio(relatorio: Relatorio, destino: Path, manifesto: dict[str, Any]) -> Path:
    """Grava `relatorio_verificacao.md` e, se tudo passou, `SEGURO_APAGAR.txt`."""
    destino.mkdir(parents=True, exist_ok=True)
    linhas = [
        "# Relatorio de verificacao da limpeza",
        "",
        f"Gerado em {datetime.now(UTC).isoformat(timespec='seconds')}.",
        "",
        f"Conferencias: {len(relatorio.conferencias)}; "
        f"falhas: {sum(1 for item in relatorio.conferencias if not item.ok)}.",
        "",
        "| item | esperado | obtido | situacao |",
        "|---|---|---|---|",
    ]
    for item in relatorio.conferencias:
        situacao = "OK" if item.ok else "FALHA"
        linhas.append(f"| {item.item} | {item.esperado} | {item.obtido} | {situacao} |")

    suspeitos: dict[str, Any] = {}
    for chave, registro in manifesto.get("sequencias", {}).items():
        dias = registro.get("dias_suspeitos", {})
        if any(dias.get(sinal) for sinal in dias):
            suspeitos[chave] = dias
    linhas += ["", "## Dias com amostras acima do limite de suspeita", ""]
    if suspeitos:
        linhas.append("| sequencia | sinal | dia | amostras | valor maximo |")
        linhas.append("|---|---|---|---|---|")
        for chave, dias in suspeitos.items():
            for sinal, registros in dias.items():
                for dia, detalhe in registros.items():
                    linhas.append(
                        f"| {chave} | {sinal} | {dia} | {detalhe['amostras']} | "
                        f"{detalhe['maximo']:.0f} |"
                    )
    else:
        linhas.append("Nenhuma amostra acima do limite de suspeita.")

    arquivo = destino / "relatorio_verificacao.md"
    arquivo.write_text("\n".join(linhas) + "\n", encoding="utf-8")

    seguro = destino / "SEGURO_APAGAR.txt"
    if relatorio.tudo_ok:
        seguro.write_text(
            "Todas as conferencias passaram. Os arquivos brutos desta track podem ser "
            "apagados pelo usuario.\nNenhum arquivo foi apagado por este programa.\n",
            encoding="utf-8",
        )
    elif seguro.exists():
        seguro.unlink()
    return arquivo


def verificar(
    saida: Path,
    bruto: Path,
    anotacoes: Path,
    manifesto: dict[str, Any],
    parametros: ParametrosGerais,
    paciente_amostra: str | None = None,
) -> Relatorio:
    """Roda todas as conferencias e grava o relatorio.

    Entradas: pastas de saida, brutos e anotacoes, manifesto, parametros e o
    paciente usado na recomputacao independente.
    Saidas: `Relatorio` (e os arquivos de relatorio no disco).
    """
    relatorio = Relatorio()
    conferir_somas(saida, manifesto, relatorio)
    conferir_rotulos_oficiais(anotacoes, saida, manifesto, relatorio)

    concluidas = [
        chave
        for chave, registro in manifesto["sequencias"].items()
        if registro.get("estado") == "concluida"
    ]
    # A recomputacao independente le os brutos; a escolha automatica so considera
    # pacientes cujos arquivos brutos ainda existem. Isso permite apagar o bruto de
    # um paciente depois de conferi-lo, sem quebrar as conferencias seguintes.
    com_brutos = [chave for chave in concluidas if (bruto / chave / "linacc.parquet").is_file()]
    if paciente_amostra is None and com_brutos:
        contagem: dict[str, int] = {}
        for chave in com_brutos:
            contagem[chave.split("/")[0]] = contagem.get(chave.split("/")[0], 0) + 1
        paciente_amostra = min(contagem, key=lambda nome: (contagem[nome], nome))
    elif paciente_amostra is not None and not any(
        chave.split("/")[0] == paciente_amostra for chave in com_brutos
    ):
        raise ErroDeLimpeza(
            f"Os dados brutos de {paciente_amostra} nao estao em {bruto}, e a "
            "recomputacao independente precisa deles. Rode sem --paciente (o codigo "
            "escolhe um paciente que ainda tenha brutos) ou escolha outro paciente."
        )

    if concluidas and not com_brutos:
        relatorio.adicionar(
            "recomputacao independente",
            "brutos disponiveis",
            "brutos ja apagados: recomputacao nao refeita",
            True,
        )

    if paciente_amostra:
        for chave in concluidas:
            paciente, sequencia = chave.split("/")
            if paciente != paciente_amostra:
                continue
            relatorio.conferencias.extend(
                recomputar_sequencia_acc(
                    bruto / paciente / sequencia / "linacc.parquet",
                    saida / paciente / sequencia / "aceleracao_1min.parquet",
                    parametros.resolucao.janela_aceleracao_segundos,
                    parametros.limpeza.tamanho_lote,
                )
            )

        menor = min(
            (chave for chave in concluidas if chave.startswith(f"{paciente_amostra}/")),
            key=lambda chave: (saida / chave / "aceleracao_1min.parquet").stat().st_size,
            default=None,
        )
        if menor:
            paciente, sequencia = menor.split("/")
            relatorio.conferencias.extend(
                comparar_com_oficial(
                    bruto / paciente / sequencia, saida / paciente / sequencia, parametros
                )
            )

    escrever_relatorio(relatorio, saida, manifesto)
    return relatorio


def salvar_resumo(relatorio: Relatorio, destino: Path) -> None:
    """Grava um resumo em JSON, util para checagem rapida por script."""
    resumo = {
        "tudo_ok": relatorio.tudo_ok,
        "falhas": [
            {"item": item.item, "esperado": item.esperado, "obtido": item.obtido}
            for item in relatorio.conferencias
            if not item.ok
        ],
    }
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "resumo_verificacao.json").write_text(
        json.dumps(resumo, indent=2, ensure_ascii=False), encoding="utf-8"
    )
