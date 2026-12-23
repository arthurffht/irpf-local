# irpf-local

**IRPF brasileiro na sua máquina.** Leia exportações da B3, calcule custo médio, apure o DARF 6015, monte as fichas PGD, compare Completa vs Simplificada, apure cripto e investimentos no exterior, audite riscos de malha fina e simule a Lei nº 15.270/2025 — offline, com `Decimal` exato e zero dependências de runtime.

[![CI](https://github.com/arthurffht/irpf-local/actions/workflows/ci.yml/badge.svg)](https://github.com/arthurffht/irpf-local/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green.svg)](LICENSE)
[![Zero dependências](https://img.shields.io/badge/depend%C3%AAncias-zero-brightgreen.svg)](pyproject.toml)
[![Offline / Zero-PII](https://img.shields.io/badge/offline-Zero--PII-0A7B83.svg)](SECURITY.md)

[English](README.md) · Português (Brasil)

## Por que `irpf-local`?

| | Apps pagos na nuvem | Planilhas manuais | **irpf-local** |
| --- | --- | --- | --- |
| Custo | Assinatura ou taxa por declaração | O seu tempo | **R$ 0** |
| Para onde vão os arquivos | Upload para o fornecedor | Ficam no disco, fáceis de errar | **Ficam no disco, Zero-PII, offline** |
| Conta | Opaca | `float` binário e copia-e-cola | **`decimal.Decimal` exato; `float` é rejeitado** |
| Base legal | Quase nunca citada linha a linha | Em geral nenhuma | **`legal_basis` em cada regra** |
| Plataformas | Navegador / app do fornecedor | Excel / LibreOffice | **Linux, macOS, Windows, Termux** |
| Assistentes de IA | Costumam enviar notas a uma API remota | Manual | **Plugin local pronto para Codex e Claude** |

O núcleo e a CLI padrão fazem **zero chamadas de rede**. A planilha da corretora não precisa sair do computador. O servidor opcional `irpf-local ui` escuta só em loopback. `irpf-local update --check-online` é a única consulta de rede, e só com autorização explícita.

## Arquitetura

```mermaid
flowchart LR
  xlsx["B3 .xlsx / CSV"] --> engine["Motor Decimal da stdlib"]
  pos["posicao_inicial.json opcional"] --> engine
  rules["2026.json"] --> engine
  engine --> darf["DARF 6015"]
  engine --> pgd["Fichas PGD"]
  engine --> lei["Relatório Lei 15.270/2025"]
  engine --> ded["Completa vs Simplificada"]
  engine --> cx["Cripto e Lei 14.754/2023"]
  engine --> audit["Auditoria de malha fina e dossiê"]
  engine --> ui["Caderno Fiscal em 127.0.0.1"]
  engine -.->|"zero chamadas de rede"| offline["offline / Zero-PII"]
```

Fluxo: `B3 .xlsx / CSV + posicao_inicial.json opcional` → motor `Decimal` da biblioteca padrão + `2026.json` embutido → DARF 6015, Fichas PGD, Lei nº 15.270/2025, Completa vs Simplificada, cripto, exterior e auditoria de malha fina. `irpf-local ui` abre esse mesmo motor numa página local.

## O que faz

- Lê exportações `.xlsx` da Área do Investidor da B3 com um leitor nativo da biblioteca padrão, aceita CSV e reconhece eventos corporativos e proventos.
- Calcula custo médio ponderado, posição inicial opcional e resultado mensal. Desdobramento, grupamento e bonificação preservam o custo total.
- Aplica o limite de isenção de R$ 20.000,00 nas vendas de ações, buckets isolados de prejuízo, compensação de IRRF e DARF 6015 com a regra de acumulação de R$ 10,00.
- Monta fichas PGD prontas para copiar (`irpf-local pgd`): Bens e Direitos, rendimentos isentos, JCP e renda variável mês a mês.
- Sinaliza o art. 6º-A da Lei nº 15.270/2025 quando os dividendos do mesmo pagador passam de R$ 50.000,00 no mês.
- Simula os arts. 3º-A, 6º-A, 11-A e 16-A da Lei nº 15.270/2025 com `Decimal` e `legal_basis` em cada item.
- Compara a declaração **Completa** com a **Simplificada** (`irpf-local deducoes`), com tetos legais e a redução anual do art. 11-A.
- Apura criptoativos em custódia no Brasil (`irpf-local cripto`) e investimentos no exterior pela Lei nº 14.754/2023 (`irpf-local exterior`), inclusive posições de 31/12 no PGD.
- Sinaliza riscos de malha fina (`irpf-local audit`) e gera um dossiê HTML imprimível.
- Abre o **Caderno Fiscal**, bancada editorial local (`irpf-local ui`) para o simulador 2026, Completa vs Simplificada, B3/DARF 6015, cripto e exterior, Fichas PGD, auditoria/dossiê e as citações das regras empacotadas.
- Roda testes unitários, de plugin e ponta a ponta da interface local em Ubuntu, macOS e Windows.
- Mostra a versão instalada e as instruções offline de atualização com `irpf-local update`.

## Começo rápido

Python 3.11 ou mais novo. Nenhum pacote de runtime além da biblioteca padrão.

```bash
pip install git+https://github.com/arthurffht/irpf-local.git
```

Ou a partir de um clone local:

```bash
git clone https://github.com/arthurffht/irpf-local.git
cd irpf-local
python -m pip install .
```

Depois gere uma planilha sintética e rode a calculadora:

```bash
python scripts/generate_demo_b3.py --output demo-b3.xlsx
irpf-local --version
irpf-local info
irpf-local rules check
irpf-local b3 demo-b3.xlsx
irpf-local pgd --demo --year 2026
irpf-local simular-2026 --renda-mensal 6500 --json
irpf-local deducoes --demo --format json
irpf-local cripto --demo --format json
irpf-local exterior --demo --format json
irpf-local audit --demo --export-html dossie.html
irpf-local ui --no-open
irpf-local update
```

`irpf-local ui` sobe um servidor em `127.0.0.1:8765` (ou na próxima porta livre) e abre o Caderno Fiscal no navegador. Use `--no-open` para não abrir o navegador, `--port` para escolher a porta e mantenha `--host` em loopback. A página não carrega fontes, CDN nem analytics.

As áreas B3 e Fichas PGD aceitam `.xlsx` / `.csv` ou a carteira demonstrativa Zero-PII, com eventos corporativos e proventos.

`scripts/generate_demo_b3.py` usa só a biblioteca padrão e grava tickers, datas e valores fictícios. Não envie exportações reais da corretora para o repositório.

## Demonstrações da CLI

Saída verificada com a planilha sintética de `scripts/generate_demo_b3.py` (PETR4 e VALE3, janeiro–fevereiro de 2026):

```text
$ irpf-local b3 demo-b3.xlsx
Eventos lidos: 4
2026-01 DARF 6015 vendas_acoes=3200.00 isencao=True imposto=0.00 pagar=0.00 acumulado=0.00
2026-02 DARF 6015 vendas_acoes=25000.00 isencao=False imposto=148.75 pagar=148.75 acumulado=0.00
DARF acumulado residual: 0.00
Aviso: estimativa independente. Não substitui profissional habilitado (Decreto-Lei nº 9.295/1946).
```

Em janeiro as vendas de ações somam R$ 3.200,00, dentro da isenção de R$ 20.000,00. Em fevereiro as vendas somam R$ 25.000,00, o ganho do mês é tributado e o DARF 6015 mostra R$ 148,75 a pagar.

Simulação da Lei nº 15.270/2025 para renda mensal tributável de R$ 6.500,00:

```text
$ irpf-local simular-2026 --renda-mensal 6500
Lei nº 15.270, de 26 de novembro de 2025
renda_mensal: 6500.00 [verified]
desconto_simplificado_mensal: 607.20 [verified]
base_mensal: 5892.80 [verified]
imposto_tabela_mensal: 711.79 [verified]
reducao_art_3a: 113.18 [verified]
imposto_mensal_devido: 598.61 [verified]
renda_anual: 78000.00 [assumption]
desconto_simplificado_anual: 15600.00 [verified]
imposto_tabela_anual: 6255.34 [verified]
reducao_art_11a: 974.88 [verified]
imposto_anual_devido: 5280.46 [verified]
dividendos_mensais: 0.00 [verified]
irrf_dividendos_art_6a: 0.00 [verified]
base_tributacao_minima_art_16a: 78000.00 [simplified]
aliquota_minima_art_16a: 0 [verified]
imposto_minimo_bruto_art_16a: 0.00 [simplified]
tributacao_minima_devida_art_16a: 0.00 [simplified]
redutor_art_16b: nao_calculado [requires_additional_data]
Simulação independente, sem valor de declaração oficial. Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946.
```

`--json` imprime os mesmos itens com as citações em `legal_basis`. Valores monetários em JSON devem ser strings ou inteiros, nunca `float` binário.

Seus próprios arquivos:

```bash
irpf-local b3 ./negociacoes-jan.xlsx ./negociacoes-fev.xlsx --json
irpf-local b3 ./negociacoes.xlsx --posicao-inicial ./posicao_inicial.json
irpf-local pgd ./negociacoes.xlsx --year 2026 --json
```

Exemplo de `posicao_inicial.json`:

```json
{
  "PETR4": {"quantidade": "100", "preco_medio": "28.50"}
}
```

## Good first issues / como contribuir

Desenvolvedoras e desenvolvedores brasileiros e de língua portuguesa são especialmente bem-vindos. Primeiras contribuições úteis:

- Incluir tickers da B3 que faltam em `src/irpf_local/rules/ativos_b3.json`, com a classe correta do ativo.
- Ampliar fixtures CSV e casos de borda em torno do limite de isenção de R$ 20.000,00.
- Melhorar notas de Termux / Windows depois de rodar a demo numa máquina real.
- Revisar o português deste README.
- Propor correção de regra tributária com o dispositivo legal citado — nunca cole uma declaração real.

Leia [CONTRIBUTING.md](CONTRIBUTING.md) antes de abrir um pull request. O código de runtime permanece na biblioteca padrão do Python 3.11+. Os testes usam somente dados sintéticos.

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Aviso legal

Este software é uma calculadora independente. Não possui vínculo com a Receita Federal, a B3 ou qualquer corretora. Os resultados são estimativas para conferência do contribuinte.

Trabalhos técnicos de contabilidade e orientação profissional continuam sujeitos ao **Decreto-Lei nº 9.295/1946**. Este projeto não substitui contador registrado no CRC nem parecer tributário. Confira a legislação oficial, as orientações da Receita Federal e os seus próprios registros antes de pagar um DARF ou entregar a declaração.

## Licença

MIT © 2026 Arthur S. Santos
