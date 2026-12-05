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
