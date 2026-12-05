# configuracoes/

Parametros gerais do projeto em arquivos YAML: semente aleatoria, track padrao,
tamanho das janelas de agregacao e opcoes de escrita do Parquet. Os arquivos sao
lidos pelo modulo `eprevention.utilitarios.config` e validados com `pydantic`.

**O que NUNCA deve entrar aqui:** caminhos do computador (isso fica no `.env`),
dados de pacientes, resultados de experimentos, senhas ou tokens.
