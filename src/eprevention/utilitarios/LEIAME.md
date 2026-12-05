# src/eprevention/utilitarios/

Funcoes de apoio usadas por todo o projeto:

- `caminhos.py` - unico lugar que le o arquivo `.env` e expoe o objeto `caminhos`
  (por exemplo, `caminhos.track1_bruto`), com mensagens de erro em portugues.
- `config.py` - le e valida `configuracoes/base.yaml` com `pydantic`.

**O que NUNCA deve entrar aqui:** valores de caminho escritos no codigo,
parametros de modelo que deveriam estar no YAML e dados de pacientes.
