# Relatório de fundos de ações com dados abertos da CVM

Pipeline em Python que baixa os informes diários de fundos publicados pela CVM, calcula métricas de retorno e risco contra CDI e Ibovespa e gera um relatório em Excel com gráficos, tudo com um único comando.

![Rentabilidade acumulada](docs/img/2_rentabilidade_acumulada.png)

## O problema

Gestoras, assessores e family offices ainda montam comparativos de fundos à mão, em planilhas. Os dados são públicos, mas estão espalhados em arquivos mensais com centenas de milhares de linhas, e a Resolução CVM 175 mudou a estrutura dos fundos (classes e subclasses), o que quebra muitas planilhas antigas.

## O que o projeto faz

- **Coleta** os informes diários da CVM (cota, patrimônio, aplicações, resgates e cotistas), o CDI do Banco Central e o Ibovespa
- **Filtra** os fundos definidos no `config.yaml`, padroniza CNPJs e trata a migração para subclasses da Resolução 175
- **Calcula** retornos (mês, ano, 12 meses e período), volatilidade, drawdown máximo, Sharpe, beta e alfa contra o Ibovespa, PL, cotistas e captação líquida
- **Detecta** variações diárias anômalas e permite neutralizar eventos que não são desempenho de gestão, sempre com o motivo documentado
- **Gera** um Excel formatado (resumo, gráficos, séries diárias e log de eventos) e três gráficos em PNG

## Exemplo de resultado

Comparativo de 10 FIAs, de dezembro de 2024 a novembro de 2026:

| Retorno em 12 meses | Risco x retorno |
|---|---|
| ![Ranking](docs/img/1_retorno_12m.png) | ![Risco x retorno](docs/img/3_risco_retorno.png) |

## Como usar

Requer Python 3.11 ou superior.

```bash
git clone https://github.com/SEU-USUARIO/relatorio-fundos-cvm.git
cd relatorio-fundos-cvm
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

O relatório é salvo em `saida/`. Na primeira execução o download dos dados leva alguns minutos; depois tudo fica em cache local.

**Para analisar outros fundos**, edite o `config.yaml`. Para descobrir o CNPJ de um fundo pelo nome:

```bash
python src/buscar_fundos.py "nome do fundo"
```

## Estrutura

```
├── config.yaml           # fundos, período e ajustes documentados
├── main.py               # roda o pipeline completo
└── src/
    ├── coleta.py         # download dos informes diários da CVM
    ├── buscar_fundos.py  # busca de CNPJ por nome no cadastro da CVM
    ├── tratamento.py     # junção dos meses, filtro e limpeza
    ├── benchmarks.py     # CDI (Banco Central) e Ibovespa
    ├── metricas.py       # retorno, risco, beta, alfa e alertas
    └── relatorio.py      # gráficos e Excel
```

## Metodologia e cuidados

- **Retorno pela cota:** líquido de taxas de administração e performance, bruto de impostos. O come-cotas reduz a quantidade de cotas, não o valor da cota.
- **Subclasses (Resolução CVM 175):** cada fundo vira uma série única, usando em cada dia a classe ou subclasse de maior PL. A continuidade da cota na migração é verificada.
- **CDI:** a taxa de um dia remunera até o dia seguinte, por isso é defasada em um dia antes da comparação com a cota.
- **Beta e alfa:** regressão dos retornos diários contra o Ibovespa. O alfa é o de Jensen, anualizado com 252 dias úteis. O Sharpe usa o CDI como taxa livre de risco.
- **Ajustes:** eventos que não são desempenho de gestão (reavaliações contábeis, erros de informe) são neutralizados apenas quando documentados no `config.yaml`, e aparecem na aba *Eventos* do relatório.
- **Fontes:** CVM (informe diário e cadastro), Banco Central (SGS, série 12) e Yahoo Finance para o Ibovespa diário, que é uma fonte não oficial.

## Tecnologias

Python · pandas · requests · matplotlib · openpyxl · PyYAML · yfinance

## Aviso

Projeto de estudo e portfólio. Os resultados não constituem recomendação de investimento.

## Autor

Carlos André · [LinkedIn](www.linkedin.com/in/carlos-andre-cfg-168610152)