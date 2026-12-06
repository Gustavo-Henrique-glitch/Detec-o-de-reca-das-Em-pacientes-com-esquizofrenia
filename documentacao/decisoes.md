# documentacao/decisoes.md

Registro das decisoes do projeto: o que foi decidido, por que e o que isso
implica. Uma decisao nova entra no fim da lista, com data. Decisao que muda
depois nao e apagada: ganha uma entrada nova dizendo que substitui a anterior.

## Modelo de entrada

```
## AAAA-MM-DD - Titulo curto da decisao

- **Decisao:** o que foi decidido.
- **Motivo:** por que foi decidido assim.
- **Alternativa descartada:** o que foi considerado e nao usado, e por que.
- **Consequencia:** o que passa a valer no codigo e no fluxo de trabalho.
```

## Decisoes iniciais (etapa 1, montagem da estrutura)

### Dados em Parquet

- **Decisao:** os dados reduzidos sao gravados em Parquet com compressao zstd.
- **Motivo:** e um formato colunar, comprime bem, guarda os tipos das colunas e e
  lido rapidamente por `pyarrow`, `polars` e `pandas`, cabendo no disco apertado
  da maquina.
- **Alternativa descartada:** CSV, que e maior, perde os tipos e obriga a
  reparsear tudo a cada leitura.
- **Consequencia:** todo codigo de leitura e escrita usa Parquet; arquivos
  Parquet nunca entram no Git.

### Processamento apenas em CPU

- **Decisao:** o PyTorch e instalado na versao somente CPU e os modelos precisam
  ser pequenos o bastante para treinar sem GPU.
- **Motivo:** a maquina nao tem GPU, tem cerca de 7 GB livres e o ambiente com
  CUDA passaria de varios GB. Modelos pequenos tambem facilitam comparar com o
  baseline dos organizadores.
- **Alternativa descartada:** versao com CUDA do PyTorch e modelos grandes.
- **Consequencia:** `torch.cuda.is_available()` deve ser `False`; ha um teste
  automatizado conferindo isso.

### Repositorio publico somente com codigo

- **Decisao:** o repositorio do GitHub guarda apenas codigo, testes, configuracao
  e documentacao. Nenhum dado da base, resultado por paciente ou peso de modelo.
- **Motivo:** a licenca da base proibe distribuir o dataset ou versoes
  modificadas, e o repositorio e publico.
- **Alternativa descartada:** versionar uma amostra pequena dos dados; mesmo uma
  amostra viola a licenca.
- **Consequencia:** `dados/` e `resultados/` ficam no `.gitignore`, ha um hook do
  pre-commit bloqueando arquivos de dados e extensoes proibidas sao ignoradas em
  qualquer pasta do repositorio.

### Tudo em portugues

- **Decisao:** nomes de modulos, funcoes, variaveis, comentarios, docstrings,
  mensagens de erro, logs, comandos e documentacao ficam em portugues, sem
  acentos nem cedilha nos identificadores. Bibliotecas e suas APIs ficam como sao.
- **Motivo:** deixa o projeto legivel para quem esta aprendendo e para a banca,
  sem traducao mental a cada linha.
- **Consequencia:** mensagens de erro de terceiros sao traduzidas nas nossas
  proprias mensagens; o codigo nao mistura idiomas.

### Caminhos do computador somente pelo `.env`

- **Decisao:** nenhum caminho do computador aparece no codigo. Todos vêm de
  variaveis `EPREVENTION_*` do arquivo `.env`, lidas por
  `src/eprevention/utilitarios/caminhos.py`, que expoe o objeto `caminhos`.
- **Motivo:** o repositorio e publico e caminhos pessoais nao podem vazar; alem
  disso, o mesmo codigo roda em outra maquina sem alterar arquivo nenhum.
- **Alternativa descartada:** editar caminho no topo de cada script.
- **Consequencia:** sem `.env` valido, o codigo para com mensagem em portugues
  mandando copiar `.env.exemplo` para `.env` e preencher.

## Decisoes da limpeza da track 1 (etapa 2)

### 2026-12-05 - Local do arquivo de sono

- **Decisao:** o arquivo de sono fica em `track1/sleep_files/Px/<sequencia>/sleep.parquet`,
  fora da pasta da sequencia; o codigo le desse caminho.
- **Motivo:** a inspecao mostrou que `sleep_files/` tem as mesmas 59 pastas das
  sequencias e que nao existe `sleep.parquet` dentro de `Px/<sequencia>/`.
- **Consequencia:** a descricao antiga (sono dentro da sequencia) fica substituida;
  o manifesto registra quantos segmentos de sono foram copiados por sequencia.

### 2026-12-05 - Um arquivo por sequencia, com manifesto

- **Decisao:** cada sequencia gera seus Parquet em
  `saida_processado/track1/Px/<sequencia>/`, e cada sequencia concluida entra no
  `manifesto.json` com contagens, dias suspeitos e origem dos rotulos.
- **Motivo:** permite retomar de onde parou sem refazer 96 GB, e permite conferir
  depois o que foi gerado sem abrir os arquivos.
- **Consequencia:** sequencia marcada como concluida e com todos os arquivos
  presentes e pulada; `--refazer` ignora o manifesto.

### 2026-12-05 - Rotulos: treino/validacao juntos, teste separado

- **Decisao:** treino e validacao em `rotulos.parquet`; teste em
  `rotulos_teste.parquet`; coluna `origem` sempre `anotacoes`.
- **Motivo:** os 19 `relapses.csv` das sequencias de teste nao trazem a coluna
  `relapse` (so `day_index`); os rotulos oficiais estao nas anotacoes. Separar o
  teste evita usa-lo por engano no treino.
- **Consequencia:** `recaida` fica preenchida em todos os dias, inclusive nos sem
  sensor, e `tem_dados` (booleano) diz se o dia tem alguma amostra de aceleracao,
  giroscopio ou frequencia cardiaca. Nenhum dia e removido nem preenchido.

### 2026-12-05 - Serie compacta de RR nao e guardada

- **Decisao:** nao guardar `(day_index, time, rr)` dos RR validos; guardar, no
  lugar, medidas por janela de 5 min, incluindo a potencia de alta frequencia.
- **Motivo:** medido em Parquet zstd, a serie compacta ocuparia de 3,85 a 4,10 GB
  para 812.375.542 RR validos, acima do limite de 1,5 GB e perto dos 5,1 GB livres.
- **Consequencia:** `frequencia_cardiaca_5min.parquet` traz RR medio, SDNN, RMSSD,
  pNN50, duas potencias de Lomb-Scargle e as contagens de RR validos e invalidos.

### 2026-12-05 - `n_fora_limite` substitui a decisao de "sem flag"

- **Decisao:** aceleracao e giroscopio guardam `n_fora_limite` (amostras com algum
  eixo acima de `limites_suspeita_escala`) e `norma_mediana`; os valores nao sao
  removidos nem corrigidos.
- **Motivo:** os brutos serao apagados depois, e sem essa contagem nao haveria como
  identificar janelas contaminadas por picos isolados.
- **Alternativa descartada:** coluna booleana `suspeita` por janela, que perderia a
  informacao de quantas amostras foram afetadas.
- **Consequencia:** a decisao anterior ("manter os valores e apenas listar os dias
  no relatorio") fica substituida; o relatorio continua listando os dias.

### 2026-12-05 - Compatibilidade com o `extract_features.py` oficial

- **Decisao:** guardar tambem as colunas necessarias para reproduzir o baseline
  oficial: `norma_media_na_faixa`, `n_na_faixa` e `lomb_oficial`.
- **Motivo:** o arquivo oficial limpa os sinais de forma diferente da nossa e usa
  outro Lomb-Scargle; sem essas colunas a comparacao com o baseline exigiria ler
  os brutos de novo.
- **Diferencas encontradas no oficial:** janela de 5 min tambem para aceleracao
  (nos usamos 1 min, como combinado); amostra descartada quando algum eixo sai de
  `[-19,6; 19,6)` na aceleracao e `[-573; 573)` no giroscopio; RR valido como
  `0 < rr <= 2000` (sem piso de 250 ms); frequencia cardiaca valida como
  `0 < fc <= 255`; norma da aceleracao calculada por amostra e depois promediada;
  Lomb-Scargle com 1.000 frequencias, `normalize=True`, tempo igual ao **indice da
  amostra** e omega de `0,15*pi/2` a `0,4*pi/2` (equivale a 0,0375-0,1 ciclos por
  amostra, e nao a 0,15-0,4 Hz); giroscopio nao entra no baseline.
- **Consequencia:** `hf_potencia` usa a faixa fisica de 0,15-0,4 Hz com tempo em
  segundos, e `lomb_oficial` repete a conta do repositorio oficial. Os dois ficam
  no arquivo para que a comparacao seja explicita, e nao uma escolha escondida.
