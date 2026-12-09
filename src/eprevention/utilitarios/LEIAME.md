# src/eprevention/utilitarios/

Funcoes de apoio usadas por todo o projeto:

- `caminhos.py` - unico lugar que le o arquivo `.env` e expoe o objeto `caminhos`
  (por exemplo, `caminhos.track1_bruto`), com mensagens de erro em portugues.
- `config.py` - le e valida `configuracoes/base.yaml` com `pydantic`.
