# irpf-local

Calculadora local de Imposto de Renda da Pessoa Física (IRPF) para operações na B3, DARF 6015 e simulação da Lei nº 15.270/2025.

Documentação em inglês: [README.md](README.md)

## O que faz

- Lê exportações `.xlsx` da Área do Investidor da B3 com um leitor nativo da biblioteca padrão, e aceita CSV como alternativa.
- Calcula custo médio ponderado, posição inicial opcional e resultado mensal.
- Aplica o limite de isenção de R$ 20.000,00 nas vendas de ações, buckets isolados de prejuízo, compensação de IRRF e DARF 6015 com a regra de acumulação de R$ 10,00.
- Simula os arts. 3º-A, 6º-A, 11-A e 16-A da Lei nº 15.270/2025 com `Decimal` e `legal_basis` em cada item.

## Arquitetura

- **Local-first:** os arquivos permanecem na sua máquina.
- **Zero-PII:** o núcleo e a CLI não fazem chamadas de rede, não enviam telemetria e não pedem CPF nem senha de corretora.
- **Zero dependências de runtime:** apenas a biblioteca padrão do Python 3.11+.
- **Somente `Decimal`:** entradas `float` são rejeitadas.
- **Caminhos portáveis:** `pathlib.Path` e UTF-8.

## Instalação

```bash
python -m pip install -e .
```

## Exemplos

```bash
irpf-local --version
irpf-local info
irpf-local rules check
irpf-local b3 ./negociacoes-jan.xlsx ./negociacoes-fev.xlsx --json
irpf-local b3 ./negociacoes.xlsx --posicao-inicial ./posicao_inicial.json
irpf-local simular-2026 --renda-mensal 6000,00 --dividendos-mensais 0 --json
```

## Aviso legal

Este software é uma calculadora independente. Não possui vínculo com a Receita Federal, a B3 ou qualquer corretora. Os resultados são estimativas para conferência do contribuinte.

Trabalhos técnicos de contabilidade e orientação profissional continuam sujeitos ao **Decreto-Lei nº 9.295/1946**. Este projeto não substitui contador registrado no CRC nem parecer tributário. Confira a legislação oficial, as orientações da Receita Federal e os seus próprios registros antes de pagar um DARF ou entregar a declaração.

## Licença

MIT © 2026 Arthur S. Santos
