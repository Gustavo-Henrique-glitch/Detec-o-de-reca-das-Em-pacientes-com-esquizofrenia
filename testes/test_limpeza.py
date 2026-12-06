"""Testes da limpeza com dados totalmente sinteticos.

Nenhum teste le a base real: tudo e gerado em `tmp_path` com valores pequenos
e conhecidos, para conferir as contas e as regras de rotulo.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from eprevention.limpeza.agregacao import resumir_sinal
from eprevention.limpeza.execucao import ErroDeLimpeza, EspacoInsuficiente, executar_limpeza
from eprevention.limpeza.frequencia_cardiaca import resumir_frequencia_cardiaca
from eprevention.limpeza.rotulos import ler_rotulos, montar_rotulos, tem_coluna_recaida
from eprevention.limpeza.verificacao import verificar
from eprevention.utilitarios.caminhos import ConfiguracaoDeCaminhos
from eprevention.utilitarios.config import ParametrosGerais

CONFIGURACAO = {
    "semente": 42,
    "track": 1,
    "nivel_log": "INFO",
    "resolucao": {
        "janela_aceleracao_segundos": 60,
        "janela_frequencia_cardiaca_segundos": 300,
    },
    "limpeza": {
        "faixa_valida": {
            "aceleracao": 19.6,
            "giroscopio": 573.0,
            "frequencia_cardiaca_minima": 0.0,
            "frequencia_cardiaca_maxima": 255.0,
            "rr_minimo_ms": 1.0,
            "rr_maximo_ms": 2000.0,
        },
        "minimo_rr_por_janela": 10,
        "lomb": {
            "faixa_hf_hz": [0.15, 0.4],
            "n_frequencias": 16,
            "n_frequencias_oficial": 16,
        },
        "limites_suspeita_escala": {"aceleracao": 500.0, "giroscopio": 5000.0},
        "espaco_minimo_livre_gb": 0.001,
        "tamanho_lote": 100_000,
    },
    "parquet": {"compressao": "zstd", "versao_formato": "2.6"},
}


@pytest.fixture()
def parametros() -> ParametrosGerais:
    """Parametros validos, iguais aos do projeto mas com lotes pequenos."""
    return ParametrosGerais.model_validate(CONFIGURACAO)


def _tabela_eixos(dia: np.ndarray, microssegundos: np.ndarray, eixos: np.ndarray) -> pa.Table:
    """Monta uma tabela no formato dos arquivos de aceleracao/giroscopio."""
    return pa.table(
        {
            "day_index": pa.array(dia, pa.int64()),
            "X": pa.array(eixos[:, 0], pa.float32()),
            "Y": pa.array(eixos[:, 1], pa.float32()),
            "Z": pa.array(eixos[:, 2], pa.float32()),
            "time": pa.array(microssegundos, pa.time64("us")),
        }
    )


def _escrever_sequencia(base: Path, dias: int = 1) -> Path:
    """Cria uma sequencia sintetica completa (4 sinais, sono, passos, rotulos)."""
    sequencia = base / "track1" / "P1" / "train_0"
    sequencia.mkdir(parents=True)
    anotacoes = base / "annotations" / "track_1" / "P1" / "train_0"
    anotacoes.mkdir(parents=True)
    sono = base / "track1" / "sleep_files" / "P1" / "train_0"
    sono.mkdir(parents=True)

    # Aceleracao: 20 Hz, 2 minutos no dia 0, valores conhecidos (+1 em X).
    amostras = 20 * 60 * 2
    dia = np.zeros(amostras, dtype=np.int64)
    microssegundos = (np.arange(amostras) * 50_000).astype(np.int64)
    eixos = np.zeros((amostras, 3), dtype=np.float32)
    eixos[:, 0] = 1.0
    eixos[:, 1] = 2.0
    eixos[:, 2] = 2.0
    eixos[0, 0] = 40.0  # fora da faixa oficial e acima do limite de suspeita
    pq.write_table(
        _tabela_eixos(dia, microssegundos, eixos), sequencia / "linacc.parquet", row_group_size=1000
    )

    giroscopio = np.zeros((amostras, 3), dtype=np.float32)
    giroscopio[:, 2] = 3.0
    pq.write_table(
        _tabela_eixos(dia, microssegundos, giroscopio),
        sequencia / "gyr.parquet",
        row_group_size=1000,
    )

    # Frequencia cardiaca: 5 Hz, 10 minutos, RR constante de 800 ms.
    batimentos = 5 * 60 * 10
    dia_fc = np.zeros(batimentos, dtype=np.int64)
    microssegundos_fc = (np.arange(batimentos) * 200_000).astype(np.int64)
    rr = np.full(batimentos, 800, dtype=np.int16)
    rr[10:20] = 0  # leituras invalidas
    pq.write_table(
        pa.table(
            {
                "day_index": pa.array(dia_fc, pa.int64()),
                "heartRate": pa.array(np.full(batimentos, 75), pa.int16()),
                "rRInterval": pa.array(rr, pa.int16()),
                "time": pa.array(microssegundos_fc, pa.time64("us")),
            }
        ),
        sequencia / "hrm.parquet",
        row_group_size=500,
    )

    pq.write_table(
        pa.table(
            {
                "totalSteps": pa.array([100], pa.int16()),
                "stepsWalking": pa.array([80], pa.int16()),
                "stepsRunning": pa.array([20], pa.int16()),
                "distance": pa.array([0.1], pa.float32()),
                "calories": pa.array([5.0], pa.float32()),
                "start_time": pa.array([0], pa.time64("us")),
                "end_time": pa.array([3_600_000_000], pa.time64("us")),
                "start_date_index": pa.array([0], pa.int64()),
                "end_date_index": pa.array([0], pa.int64()),
            }
        ),
        sequencia / "step.parquet",
    )

    pq.write_table(
        pa.table(
            {
                "start_time": pa.array([1_000_000], pa.time64("us")),
                "end_time": pa.array([28_000_000_000], pa.time64("us")),
                "start_date_index": pa.array([-1], pa.int64()),
                "end_date_index": pa.array([0], pa.int64()),
            }
        ),
        sono / "sleep.parquet",
    )

    _escrever_relapses(sequencia / "relapses.csv", dias, com_recaida=True)
    _escrever_relapses(anotacoes / "relapses.csv", dias, com_recaida=True)
    return base


def _escrever_relapses(arquivo: Path, dias: int, com_recaida: bool) -> None:
    """Escreve um `relapses.csv` sintetico, com ou sem a coluna `relapse`."""
    campos = ["relapse", "day_index"] if com_recaida else ["day_index"]
    with arquivo.open("w", encoding="utf-8", newline="") as manipulador:
        escritor = csv.writer(manipulador)
        escritor.writerow(campos)
        for dia in range(dias):
            escritor.writerow([0, dia] if com_recaida else [dia])


def _caminhos(base: Path) -> ConfiguracaoDeCaminhos:
    """Monta a configuracao de caminhos apontando para as pastas sinteticas."""
    saida = base / "saida"
    saida.mkdir(exist_ok=True)
    (base / "track2").mkdir(exist_ok=True)
    return ConfiguracaoDeCaminhos(
        raiz_dados=base,
        track1_bruto=base / "track1",
        track2_bruto=base / "track2",
        anotacoes=base / "annotations",
        saida_processado=saida,
    )


def test_agregacao_de_1_minuto_conta_tudo_sem_remover(
    tmp_path: Path, parametros: ParametrosGerais
) -> None:
    """A janela soma as 1.200 amostras do minuto, inclusive a amostra fora da faixa."""
    base = _escrever_sequencia(tmp_path)
    tabela, resumo = resumir_sinal(
        base / "track1" / "P1" / "train_0" / "linacc.parquet",
        largura_segundos=60,
        limite_faixa=19.6,
        limite_suspeita=500.0,
        tamanho_lote=100_000,
    )

    assert tabela.num_rows == 2
    assert resumo["linhas_brutas"] == 2_400
    assert int(tabela.column("n_amostras").to_numpy().sum()) == 2_400
    assert list(tabela.column("minuto").to_numpy()) == [0, 1]

    primeiro = 0
    assert float(tabela.column("x_media")[primeiro].as_py()) == pytest.approx(
        (40.0 + 1.0 * 1199) / 1200, rel=1e-5
    )
    assert int(tabela.column("n_na_faixa")[primeiro].as_py()) == 1199
    assert int(tabela.column("n_fora_limite")[primeiro].as_py()) == 0
    assert float(tabela.column("norma_media_na_faixa")[primeiro].as_py()) == pytest.approx(3.0)

    # A janela do segundo minuto nao tem amostra fora da faixa.
    segundo = 1
    assert int(tabela.column("n_na_faixa")[segundo].as_py()) == 1200
    assert float(tabela.column("norma_media")[segundo].as_py()) == pytest.approx(3.0)
    assert float(tabela.column("norma_mediana")[segundo].as_py()) == pytest.approx(3.0)


def test_agregacao_marca_amostra_acima_do_limite_de_suspeita(
    tmp_path: Path, parametros: ParametrosGerais
) -> None:
    """Amostra acima de `limites_suspeita_escala` entra no dado e em `n_fora_limite`."""
    base = _escrever_sequencia(tmp_path)
    tabela, resumo = resumir_sinal(
        base / "track1" / "P1" / "train_0" / "linacc.parquet",
        largura_segundos=60,
        limite_faixa=19.6,
        limite_suspeita=30.0,
        tamanho_lote=100_000,
    )

    assert int(tabela.column("n_fora_limite")[0].as_py()) == 1
    assert resumo["dias_suspeitos"]["0"]["amostras"] == 1
    assert resumo["dias_suspeitos"]["0"]["maximo"] == pytest.approx(40.0)
    # O valor continua na media: nao houve remocao.
    assert float(tabela.column("x_max")[0].as_py()) == pytest.approx(40.0)


def test_frequencia_cardiaca_1min_e_5min(tmp_path: Path, parametros: ParametrosGerais) -> None:
    """Calcula RR medio, SDNN, RMSSD, pNN50 e conta as leituras invalidas."""
    base = _escrever_sequencia(tmp_path)
    curta, longa, resumo = resumir_frequencia_cardiaca(
        base / "track1" / "P1" / "train_0" / "hrm.parquet",
        largura_curta=60,
        largura_longa=300,
        rr_minimo=1.0,
        rr_maximo=2000.0,
        fc_minimo=0.0,
        fc_maximo=255.0,
        minimo_rr_por_janela=10,
        frequencias_hf=np.linspace(0.15, 0.4, 16),
        n_frequencias_oficial=16,
        tamanho_lote=100_000,
    )

    assert curta.num_rows == 10
    assert longa.num_rows == 2
    assert resumo["linhas_brutas"] == 3_000

    assert int(curta.column("n_leituras").to_numpy().sum()) == 3_000
    assert int(curta.column("n_invalidas").to_numpy().sum()) == 10
    assert float(curta.column("fc_media")[0].as_py()) == pytest.approx(75.0)

    # RR constante de 800 ms: desvio zero e sem diferencas entre batimentos.
    assert float(longa.column("rr_medio_ms")[0].as_py()) == pytest.approx(800.0)
    assert float(longa.column("sdnn_ms")[0].as_py()) == pytest.approx(0.0)
    sem_invalidos = len(longa) - 1
    assert float(longa.column("rmssd_ms")[sem_invalidos].as_py()) == pytest.approx(0.0)


def test_rotulos_mantem_todos_os_dias_e_marcam_tem_dados(tmp_path: Path) -> None:
    """Dia rotulado sem sensor continua na tabela, com `tem_dados` falso."""
    arquivo = tmp_path / "relapses.csv"
    _escrever_relapses(arquivo, dias=3, com_recaida=True)

    tabela, resumo = montar_rotulos(arquivo, dias_com_dados={0, 2}, testar=False)

    assert tabela.num_rows == 3
    assert list(tabela.column("tem_dados").to_numpy()) == [True, False, True]
    assert resumo["dias_rotulados"] == 3
    assert resumo["dias_rotulados_sem_dados"] == 1
    assert resumo["arquivo_destino"] == "rotulos.parquet"
    assert set(tabela.column("origem").to_pylist()) == {"anotacoes"}


def test_rotulos_de_teste_vao_para_arquivo_separado(tmp_path: Path) -> None:
    """Sequencia de teste grava em `rotulos_teste.parquet`."""
    arquivo = tmp_path / "relapses.csv"
    _escrever_relapses(arquivo, dias=2, com_recaida=True)

    _, resumo = montar_rotulos(arquivo, dias_com_dados={0, 1}, testar=True)

    assert resumo["arquivo_destino"] == "rotulos_teste.parquet"


def test_csv_sem_coluna_recaida_nao_serve_de_fonte(tmp_path: Path) -> None:
    """O CSV das sequencias de teste nao traz `relapse` e o codigo avisa."""
    arquivo = tmp_path / "relapses.csv"
    _escrever_relapses(arquivo, dias=2, com_recaida=False)

    assert tem_coluna_recaida(arquivo) is False
    with pytest.raises(ValueError, match="relapse"):
        ler_rotulos(arquivo)


def test_limpeza_completa_e_retomada(tmp_path: Path, parametros: ParametrosGerais) -> None:
    """Roda a limpeza, confere os arquivos e, na segunda vez, pula pelo manifesto."""
    base = _escrever_sequencia(tmp_path)
    caminhos = _caminhos(base)

    manifesto = executar_limpeza(parametros, caminhos, track=1)

    destino = base / "saida" / "track1" / "P1" / "train_0"
    for nome in (
        "aceleracao_1min.parquet",
        "giroscopio_1min.parquet",
        "frequencia_cardiaca_1min.parquet",
        "frequencia_cardiaca_5min.parquet",
        "sono.parquet",
        "passos.parquet",
        "rotulos.parquet",
    ):
        assert (destino / nome).is_file(), nome

    registro = manifesto["sequencias"]["P1/train_0"]
    assert registro["estado"] == "concluida"
    assert registro["rotulos"]["origem"] == "anotacoes"
    assert registro["sono"]["arquivo_encontrado"] is True

    marca = (destino / "aceleracao_1min.parquet").stat().st_mtime_ns
    segundo = executar_limpeza(parametros, caminhos, track=1)
    assert segundo["sequencias"]["P1/train_0"]["estado"] == "concluida"
    assert (destino / "aceleracao_1min.parquet").stat().st_mtime_ns == marca


def test_verificacao_aprova_dados_sinteticos(tmp_path: Path, parametros: ParametrosGerais) -> None:
    """A verificacao confere somas, rotulos e recomputa por outro caminho."""
    base = _escrever_sequencia(tmp_path)
    caminhos = _caminhos(base)
    manifesto = executar_limpeza(parametros, caminhos, track=1)

    relatorio = verificar(
        base / "saida" / "track1",
        base / "track1",
        base / "annotations" / "track_1",
        manifesto,
        parametros,
        paciente_amostra="P1",
    )

    falhas = [item.item for item in relatorio.conferencias if not item.ok]
    assert falhas == []
    assert (base / "saida" / "track1" / "SEGURO_APAGAR.txt").is_file()


def test_aborta_quando_falta_espaco(tmp_path: Path, parametros: ParametrosGerais) -> None:
    """Espaco livre abaixo do minimo interrompe antes de processar."""
    base = _escrever_sequencia(tmp_path)
    caminhos = _caminhos(base)
    exigente = parametros.model_copy(
        update={
            "limpeza": parametros.limpeza.model_copy(update={"espaco_minimo_livre_gb": 10_000.0})
        }
    )

    with pytest.raises(EspacoInsuficiente):
        executar_limpeza(exigente, caminhos, track=1)


def test_erro_claro_quando_track_nao_existe(tmp_path: Path, parametros: ParametrosGerais) -> None:
    """Pasta da track ausente gera mensagem em portugues."""
    caminhos = _caminhos(tmp_path)
    (tmp_path / "annotations" / "track_1").mkdir(parents=True, exist_ok=True)

    with pytest.raises(ErroDeLimpeza, match="nao existe"):
        executar_limpeza(parametros, caminhos, track=1)


def test_manifesto_grava_dias_suspeitos(tmp_path: Path, parametros: ParametrosGerais) -> None:
    """O manifesto registra os dias com amostras acima do limite de suspeita."""
    base = _escrever_sequencia(tmp_path)
    caminhos = _caminhos(base)
    limites = parametros.limpeza.limites_suspeita_escala.model_copy(update={"aceleracao": 30.0})
    limpeza = parametros.limpeza.model_copy(update={"limites_suspeita_escala": limites})
    parametros = parametros.model_copy(update={"limpeza": limpeza})

    executar_limpeza(parametros, caminhos, track=1)

    manifesto = json.loads(
        (base / "saida" / "track1" / "manifesto.json").read_text(encoding="utf-8")
    )
    dias = manifesto["sequencias"]["P1/train_0"]["dias_suspeitos"]["aceleracao"]
    assert "0" in dias
    assert dias["0"]["amostras"] == 1


def test_verificacao_funciona_depois_de_apagar_o_bruto(
    tmp_path: Path, parametros: ParametrosGerais
) -> None:
    """Apagar o bruto de um paciente nao quebra a conferencia; pedir o dele, sim."""
    import shutil

    base = _escrever_sequencia(tmp_path)
    caminhos = _caminhos(base)
    manifesto = executar_limpeza(parametros, caminhos, track=1)
    shutil.rmtree(base / "track1" / "P1")

    relatorio = verificar(
        base / "saida" / "track1",
        base / "track1",
        base / "annotations" / "track_1",
        manifesto,
        parametros,
    )

    assert any("recomputacao nao refeita" in item.obtido for item in relatorio.conferencias)
    # As conferencias que so usam as saidas continuam valendo.
    assert all(item.ok for item in relatorio.conferencias if "brutos" not in item.esperado)
    with pytest.raises(ErroDeLimpeza, match="recomputacao independente"):
        verificar(
            base / "saida" / "track1",
            base / "track1",
            base / "annotations" / "track_1",
            manifesto,
            parametros,
            paciente_amostra="P1",
        )


def test_sono_dentro_da_sequencia_como_na_track2(
    tmp_path: Path, parametros: ParametrosGerais
) -> None:
    """Na track 2 o sleep.parquet fica na sequencia; o codigo acha os dois locais."""
    base = _escrever_sequencia(tmp_path)
    sequencia = base / "track1" / "P1" / "train_0"
    sono_antigo = base / "track1" / "sleep_files" / "P1" / "train_0" / "sleep.parquet"
    sono_novo = sequencia / "sleep.parquet"
    sono_antigo.replace(sono_novo)
    sono_antigo.parent.rmdir()
    caminhos = _caminhos(base)

    manifesto = executar_limpeza(parametros, caminhos, track=1)

    registro = manifesto["sequencias"]["P1/train_0"]["sono"]
    assert registro["local"] == "sequencia"
    assert registro["arquivo_encontrado"] is True
    tabela = pq.read_table(base / "saida" / "track1" / "P1" / "train_0" / "sono.parquet")
    assert tabela.num_rows == 1


def test_sem_sono_registra_ausencia(tmp_path: Path) -> None:
    """Sem sleep.parquet, o caminho devolvido e o da track 1 e nada e inventado."""
    from eprevention.limpeza.execucao import localizar_sono

    caminho = localizar_sono(tmp_path, "P1", "train_0")

    assert caminho == tmp_path / "sleep_files" / "P1" / "train_0" / "sleep.parquet"
