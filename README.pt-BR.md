# irpf-local

**IRPF brasileiro na sua máquina.** Por que entregar planilha da B3, CPF, salário e histórico de cripto a um aplicativo pago na nuvem, se a biblioteca padrão do Python faz a mesma conta no seu computador?

[![CI](https://github.com/arthurffht/irpf-local/actions/workflows/ci.yml/badge.svg)](https://github.com/arthurffht/irpf-local/actions/workflows/ci.yml)
[![Última versão](https://img.shields.io/github/v/release/arthurffht/irpf-local?label=vers%C3%A3o)](https://github.com/arthurffht/irpf-local/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green.svg)](LICENSE)
[![Zero dependências](https://img.shields.io/badge/depend%C3%AAncias-zero-brightgreen.svg)](pyproject.toml)
[![Sem rede / Zero-PII](https://img.shields.io/badge/sem%20rede-Zero--PII-0A7B83.svg)](SECURITY.md)

[English](README.md) · Português (Brasil)

O `irpf-local` calcula o Imposto de Renda da Pessoa Física no computador do contribuinte. Lê exportações da B3, calcula custo médio em `decimal.Decimal`, apura o DARF 6015, compara Completa vs. Simplificada, precifica cripto em custódia no Brasil e investimentos no exterior, aponta riscos de malha fina e monta fichas prontas para o PGD, o Programa Gerador da Declaração da Receita Federal. O Caderno Fiscal, a interface local, escuta só em `127.0.0.1`. Dependências de execução: nenhuma. Zero-PII significa que a planilha da corretora e o CPF não saem do disco.

## Caderno Fiscal · v0.5.0

Capturas reais da interface local, que funciona inteira em português ou inglês, inclusive as mensagens e o dossiê impresso. Os números da demonstração são sintéticos. Papel Moeda é o tema claro; Tinta Escura é o tema escuro.

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/caderno-completa-vs-simplificada.png" alt="Caderno Fiscal em Papel Moeda: Completa vs. Simplificada para um domicílio sintético de 2026" width="100%">
      <p><strong>Papel Moeda · Completa vs. Simplificada.</strong> Renda tributável anual de R$&nbsp;120.000,00, dois dependentes, despesas médicas de R$&nbsp;8.000,00, educação, INSS e PGBL. O desconto simplificado resulta em imposto de R$&nbsp;17.244,34; o modelo completo, em R$&nbsp;10.514,63, com economia de R$&nbsp;6.729,71. Educação e PGBL acima do teto legal aparecem ao lado do campo e no resultado.</p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/caderno-cripto-exterior-dark.png" alt="Caderno Fiscal em Tinta Escura: apuração mensal de cripto com isenção de R$ 35 mil" width="100%">
      <p><strong>Tinta Escura · Cripto e Exterior.</strong> Livro sintético de criptoativos, mês a mês. Em fevereiro as vendas somam R$&nbsp;18.980,00, dentro da isenção de R$&nbsp;35.000,00. Em março as vendas somam R$&nbsp;48.970,00, o ganho é tributado e o DARF&nbsp;4600 mostra R$&nbsp;1.042,22. O exterior usa a PTAX informada no arquivo; a calculadora não busca cotação.</p>
    </td>
  </tr>
  <tr>
    <td colspan="2" valign="top">
      <img src="docs/screenshots/caderno-auditoria-dossie.png" alt="Caderno Fiscal: auditoria de malha fina com totais por severidade e ações do dossiê imprimível" width="100%">
      <p><strong>Auditoria e dossiê imprimível.</strong> Lista demonstrativa com 12 achados: 7 altos, 5 médios, 0 informativos. Os itens de severidade alta na tela incluem renda anual acima de R$&nbsp;600.000,00 (Lei nº&nbsp;15.270/2025, art.&nbsp;16-A), alienações de criptoativos acima de R$&nbsp;35.000,00 em março de 2026 e DARF&nbsp;6015 em aberto em fevereiro de 2026. O dossiê, logo abaixo da lista, é impresso, salvo em PDF ou baixado em HTML sem sair deste computador.</p>
    </td>
  </tr>
</table>

## Por que isto existe — os números de 2026

| Número | O que mede | Fonte |
| --- | --- | --- |
| **44.393.571** | Declarações do IRPF 2026 entregues, recorde histórico, cerca de **2,4%** acima do exercício anterior. **78%** ainda foram pelo PGD de mesa; **59,8%** usaram a pré-preenchida. | [Receita Federal, junho de 2026](https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/junho/irpf-2026-registra-recorde-de-entrega-de-declaracoes) |
| **~15 milhões** | Pessoas alcançadas pela Lei nº 15.270/2025 a partir de janeiro de 2026: **10 milhões** passam a ser isentas até R$&nbsp;5.000,00 por mês e **5 milhões** têm redução gradual até R$&nbsp;7.350,00 por mês. | [Ministério da Fazenda, novembro de 2025](https://www.gov.br/fazenda/pt-br/assuntos/noticias/2025/novembro/presidente-sanciona-lei-que-amplia-isencao-do-imposto-de-renda-para-quem-ganha-ate-r-5-mil) |
| **6,04 milhões** | Investidores pessoa física em renda variável na B3 em outubro de 2026, alta de **21%** sobre o fim de 2022. | [B3, novembro de 2026](https://www.b3.com.br/pt_br/noticias/renda-variavel-chega-a-6-milhoes-de-investidores-com-avanco-de-mulheres-40-e-regioes-fora-do-sudeste.htm) |
| **141.594 / R$&nbsp;498,5 milhões** | Contribuintes e restituições atrasadas no lote residual da malha fina de dezembro de 2026, depois da correção de pendências. O mesmo lote também traz restituições residuais de anos anteriores. | [Agência Brasil, dezembro de 2026](https://agenciabrasil.ebc.com.br/economia/noticia/2026-12/receita-abre-consulta-lote-da-malha-fina-do-imposto-de-renda) · [Receita Federal, dezembro de 2026](https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/dezembro/receita-federal-abre-consulta-ao-lote-residual-de-restituicao-do-irpf-2026-nesta-terca-feira-22) |

A Lei nº 15.270/2025 também retém **10%** quando os dividendos da mesma fonte pagadora passam de R$&nbsp;50.000,00 no mês (art.&nbsp;6º-A) e aplica o IRPFM, a tributação mínima, quando a renda anual passa de R$&nbsp;600.000,00 (art.&nbsp;16-A). Fonte: [Lei nº 15.270/2025](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/l15270.htm).

No primeiro trimestre de 2026 a B3 já contava **4 milhões** de investidores em ações à vista, **3,3 milhões** em fundos listados e **823,4 mil** em ETFs. Fonte: [B3, julho de 2026](https://www.b3.com.br/pt_br/noticias/avanco-dos-etfs-destacam-evolucao-do-investidor-pessoa-fisica-na-b3.htm).

O trabalho da declaração é concreto. Uma família agora concilia negócios na B3, eventos corporativos, FIIs, cripto, posição no exterior e as reduções legais de 2026. As opções comuns são um aplicativo pago na nuvem que recebe a exportação, ou uma planilha pessoal que escorrega no `float` binário. O `irpf-local` deixa o arquivo no disco, grava cada valor monetário como texto `Decimal` e cita a base legal em cada regra.

## Começo rápido

Python 3.11 ou mais novo. Dois comandos:

```bash
pip install git+https://github.com/arthurffht/irpf-local.git
irpf-local ui
```

Consulte as [publicações no GitHub](https://github.com/arthurffht/irpf-local/releases) para baixar os pacotes já publicados.

A partir de um clone:

```bash
git clone https://github.com/arthurffht/irpf-local.git
cd irpf-local
python -m pip install .
```

`irpf-local ui` sobe um servidor em `127.0.0.1:8765` (ou na próxima porta livre) e abre o Caderno Fiscal. Use `--no-open` para não abrir o navegador, `--port` para escolher a porta e mantenha `--host` em `127.0.0.1`. A página não carrega fontes, redes de distribuição nem métricas de uso.

O seletor `PT-BR | EN` na barra superior troca a interface inteira, as mensagens do servidor e o dossiê. A primeira visita segue o idioma do navegador; `?lang=pt` ou `?lang=en` no endereço tem prioridade.

A página de Auditoria usa apenas dados fictícios, inclusive no dossiê. Ela não lê arquivos enviados nas outras páginas. Para verificar seus próprios dados, execute `irpf-local audit --help` no terminal.

Depois rode as demonstrações sintéticas:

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
irpf-local update
```

`scripts/generate_demo_b3.py` usa só a biblioteca padrão e grava tickers, datas e valores fictícios. Não envie exportações reais da corretora para o repositório.

| | Aplicativos pagos na nuvem | Planilhas manuais | **irpf-local** |
| --- | --- | --- | --- |
| Custo | Assinatura ou taxa por declaração | O seu tempo | **R$ 0 · MIT** |
| Para onde vão os arquivos | Envio ao fornecedor | Ficam no disco, fáceis de errar | **Ficam no disco · Zero-PII · sem rede** |
| Conta | Opaca | `float` binário e copia-e-cola | **`decimal.Decimal`; `float` é rejeitado** |
| Base legal | Quase nunca citada linha a linha | Em geral nenhuma | **`legal_basis` em cada cálculo** |
| Execução | Pilha do fornecedor | Excel / LibreOffice | **0 dependências de execução de terceiros** |
| Testes | Fechados | Nenhum | **113 testes · Ubuntu, macOS, Windows · Python 3.11–3.13** |
| Plataformas | Navegador / aplicativo do fornecedor | Planilha | **Linux, macOS, Windows, Termux** |

## O que a v0.5.0 faz

1. **Simulador da Lei nº 15.270/2025** (`simular-2026`) — redução mensal e anual, retenção sobre dividendos e esboço da tributação mínima, cada linha com `legal_basis`.
2. **Completa vs. Simplificada e deduções** (`deducoes`) — desconto simplificado de 20% limitado a R$&nbsp;17.640,00, deduções da Lei nº&nbsp;9.250/1995, redução anual do art.&nbsp;11-A, imposto a pagar ou a restituir e o modelo mais barato.
3. **B3, eventos corporativos, proventos e DARF 6015** (`b3`) — leitor nativo de `.xlsx`, CSV de reserva, custo médio, isenção de R$&nbsp;20.000,00 nas vendas de ações, desdobramento / grupamento / bonificação, dividendos, JCP, rendimentos de FII, compensação de IRRF e acumulação de DARF abaixo de R$&nbsp;10,00.
4. **Criptoativos (IN RFB nº 1.888/2019) e exterior (Lei nº 14.754/2023)** (`cripto`, `exterior`) — custo médio móvel, isenção mensal de R$&nbsp;35.000,00, DARF&nbsp;4600, PTAX informada no arquivo, alíquota anual de 15% no exterior, compensação de prejuízo e crédito de imposto pago lá fora limitado a 15%.
5. **Fichas prontas para o PGD** (`pgd`) — Bens e Direitos, rendimentos isentos, JCP exclusivo, renda variável mês a mês, grupo 08 de cripto e posição de 31/12 no exterior.
6. **Detector de malha fina e dossiê fiscal imprimível** (`audit`) — severidade, dispositivo legal e próximo passo para DARF em aberto, limites de isenção, evento corporativo faltante, tetos de dividendos e IRPFM, tetos de dedução, cripto e exterior; dossiê HTML para imprimir ou salvar em PDF.
7. **Caderno Fiscal local** (`ui`) e o conferente local de regras (`rules check`, `update`) — português e inglês, Papel Moeda / Tinta Escura, de 360px a telas largas, só em `127.0.0.1`, `2026.json` empacotado.

## Garantias de engenharia

- A execução usa só a biblioteca padrão do Python 3.11+. Dependências de execução de terceiros: **zero**.
- Dinheiro e quantidade usam `decimal.Decimal`. `float` é rejeitado na linha de comando e no JSON.
- O núcleo e a linha de comando padrão fazem **zero chamadas de rede**. Os testes incluem uma trava de soquete.
- `irpf-local ui` escuta só em `127.0.0.1`, confere o cabeçalho `Host`, exige um token por processo em `POST /api/*` e envia uma política de segurança de conteúdo estrita.
- Cada item calculado traz citação em `legal_basis`. Se `rules check` falhar, a calculadora para.
- **113** testes automatizados rodam em Ubuntu, macOS e Windows, no Python 3.11, 3.12 e 3.13.
- Testes e demonstrações usam só dados sintéticos. Planilha real de corretora não entra no repositório.
- `irpf-local update --check-online` é a única consulta de rede, e só com autorização explícita.

## Arquitetura

```mermaid
flowchart LR
  xlsx["B3 .xlsx / CSV"] --> engine["Motor Decimal da biblioteca padrão"]
  pos["posição inicial opcional"] --> engine
  rules["2026.json"] --> engine
  engine --> darf["DARF 6015"]
  engine --> pgd["Fichas PGD"]
  engine --> lei["Relatório Lei 15.270/2025"]
  engine --> ded["Completa vs Simplificada"]
  engine --> cx["Cripto e Lei 14.754/2023"]
  engine --> audit["Auditoria de malha fina e dossiê"]
  engine --> ui["Caderno Fiscal em 127.0.0.1"]
  engine -.->|"zero chamadas de rede"| offline["sem rede / Zero-PII"]
```

Fluxo: `B3 .xlsx / CSV + posição inicial opcional` → motor `Decimal` da biblioteca padrão + `2026.json` embutido → DARF 6015, Fichas PGD, Lei nº 15.270/2025, Completa vs Simplificada, cripto, exterior e auditoria de malha fina. `irpf-local ui` abre esse mesmo motor numa página local.

## Demonstrações da linha de comando

Saída verificada com a planilha sintética de `scripts/generate_demo_b3.py` (PETR4 e VALE3, janeiro–fevereiro de 2026):

```text
$ irpf-local b3 demo-b3.xlsx
Eventos lidos: 4
2026-01 DARF 6015 vendas_acoes=3200.00 isencao=True imposto=0.00 pagar=0.00 acumulado=0.00
2026-02 DARF 6015 vendas_acoes=25000.00 isencao=False imposto=148.75 pagar=148.75 acumulado=0.00
DARF acumulado residual: 0.00
Aviso: estimativa independente. Não substitui profissional habilitado (Decreto-Lei nº 9.295/1946).
```

Em janeiro as vendas de ações somam R$&nbsp;3.200,00, dentro da isenção de R$&nbsp;20.000,00. Em fevereiro as vendas somam R$&nbsp;25.000,00, o ganho do mês é tributado e o DARF 6015 mostra R$&nbsp;148,75 a pagar.

Simulação da Lei nº 15.270/2025 para renda mensal tributável de R$&nbsp;6.500,00:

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

`--json` imprime os mesmos itens com as citações em `legal_basis`. Valores monetários em JSON devem ser textos ou inteiros, nunca `float` binário.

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

## Cobertura legal

As regras do ano-calendário 2026 citam, entre outros:

- Lei nº 11.033/2004 (alíquotas de 15% / 20%, IRRF de 0,005%, isenção mensal de R$&nbsp;20.000,00 nas vendas de ações)
- Lei nº 9.959/2000 art. 8º (IRRF de 1% no day trade)
- Lei nº 9.430/1996 art. 68 (DARF abaixo de R$&nbsp;10,00)
- Lei nº 8.668/1993 art. 18 (ganhos de FII a 20%)
- Lei nº 15.270/2025 (redução mensal/anual, retenção sobre dividendos, tributação mínima)
- Lei nº 9.250/1995 arts. 8º e 10 (deduções legais e desconto simplificado)
- Lei nº 8.981/1995 art. 21 / IN RFB nº 1.888/2019 (ganho de capital em cripto)
- Lei nº 14.754/2023 (investimentos financeiros no exterior a 15%)

A MP 1.303/2025 perdeu validade; as regras de bolsa anteriores continuam sendo as codificadas aqui.

## Como contribuir

Desenvolvedoras e desenvolvedores brasileiros e de língua portuguesa são especialmente bem-vindos. Primeiras contribuições úteis:

- Incluir tickers da B3 que faltam em `src/irpf_local/rules/ativos_b3.json`, com a classe correta do ativo.
- Ampliar arquivos CSV de exemplo e casos de borda em torno do limite de isenção de R$&nbsp;20.000,00.
- Melhorar notas de Termux / Windows depois de rodar a demonstração numa máquina real.
- Revisar o português deste README.
- Propor correção de regra tributária com o dispositivo legal citado — nunca cole uma declaração real.

Leia [CONTRIBUTING.md](CONTRIBUTING.md) antes de abrir uma contribuição. O código de execução permanece na biblioteca padrão do Python 3.11+. Os testes usam somente dados sintéticos.

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Integração com agentes de IA (somente local)

Este repositório traz manifestos de plugin local e um arquivo de habilidade:

- `.claude-plugin/plugin.json`
- `.codex-plugin/plugin.json`
- `skills/irpf-local/SKILL.md`

Um agente nesta máquina deve chamar a linha de comando local, manter os arquivos da corretora no disco e citar o `legal_basis` da saída `--json`. Arquivo fiscal pessoal fica fora de API remota.

## Aviso legal

Este software é uma calculadora independente. Não possui vínculo com a Receita Federal, a B3 ou qualquer corretora. Os resultados são estimativas para conferência do contribuinte.

Trabalhos técnicos de contabilidade e orientação profissional continuam sujeitos ao **Decreto-Lei nº 9.295/1946**. Este projeto não substitui contador registrado no CRC nem parecer tributário. Confira a legislação oficial, as orientações da Receita Federal e os seus próprios registros antes de pagar um DARF ou entregar a declaração.

## Licença

MIT © 2026 Arthur S. Santos
