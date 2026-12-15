"""Métricas: monta a série de retornos de cada fundo e calcula retorno e risco."""

from pathlib import Path

import numpy as np
import pandas as pd

from benchmarks import baixar_cdi, baixar_ibovespa
from tratamento import carregar_config

RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_BASE = RAIZ / "dados" / "processados" / "informe_diario_fundos.csv"
ARQUIVO_COTAS = RAIZ / "dados" / "processados" / "cotas_ajustadas.csv"
ARQUIVO_METRICAS = RAIZ / "dados" / "processados" / "metricas.csv"

DIAS_UTEIS_ANO = 252
LIMITE_ALERTA = 0.10  # variações diárias acima de ±10% viram alerta


def carregar_base() -> pd.DataFrame:
    base = pd.read_csv(ARQUIVO_BASE, parse_dates=["DT_COMPTC"], dtype={"CNPJ": str})
    base["ID_SUBCLASSE"] = base["ID_SUBCLASSE"].fillna("")
    return base


def retornos_fundo(dados: pd.DataFrame) -> tuple[pd.Series, list]:
    """Série de retornos diários de um fundo.

    Regra: em cada dia, usa a linha de maior PL (a classe antes da migração para
    a Resolução 175 e, depois, a subclasse principal). Devolve também a lista de
    datas em que houve troca de série, para conferência.
    """
    principal = (
        dados.sort_values("VL_PATRIM_LIQ")
        .groupby("DT_COMPTC")
        .tail(1)
        .sort_values("DT_COMPTC")
        .set_index("DT_COMPTC")
    )
    retorno = principal["VL_QUOTA"].pct_change().dropna()
    trocas = principal.index[principal["ID_SUBCLASSE"].ne(principal["ID_SUBCLASSE"].shift())][1:]
    return retorno, list(trocas)


def aplicar_ajustes(ret: pd.Series, nome: str, config: dict) -> pd.Series:
    """Neutraliza (zera) retornos de datas listadas em `ajustes` no config.yaml.

    Usado para eventos que não são desempenho econômico, como reavaliações
    contábeis ou erros de informe. Cada ajuste precisa ter um motivo documentado.
    """
    ret = ret.copy()
    for ajuste in config.get("ajustes") or []:
        if ajuste["fundo"] != nome:
            continue
        data = pd.Timestamp(ajuste["data"])
        if data in ret.index:
            print(f"  {nome}: retorno de {ret[data]:+.1%} em {data.date()} neutralizado ({ajuste['motivo']})")
            ret[data] = 0.0
    return ret


def retorno_entre(indice: pd.Series, data_ref: pd.Timestamp) -> float:
    """Retorno acumulado do último dia de `indice` contra o último dia até `data_ref`."""
    anteriores = indice.loc[:data_ref]
    if anteriores.empty:
        return np.nan
    return indice.iloc[-1] / anteriores.iloc[-1] - 1


def drawdown_maximo(indice: pd.Series) -> float:
    return (indice / indice.cummax() - 1).min()


def calcular_metricas(ret: pd.Series, ret_cdi: pd.Series, ret_ibov: pd.Series) -> dict:
    """Métricas de um ativo a partir dos retornos diários."""
    indice = pd.concat([pd.Series([1.0], index=[ret.index[0] - pd.Timedelta(days=1)]),
                        (1 + ret).cumprod()])
    fim = indice.index[-1]

    alinhado = pd.concat({"ativo": ret, "cdi": ret_cdi, "ibov": ret_ibov}, axis=1, sort=True).dropna()
    excesso = alinhado["ativo"] - alinhado["cdi"]
    vol = ret.std() * np.sqrt(DIAS_UTEIS_ANO)
    var_ibov = alinhado["ibov"].var()
    beta = alinhado["ativo"].cov(alinhado["ibov"]) / var_ibov if var_ibov > 0 else np.nan
    alfa = (excesso.mean() - beta * (alinhado["ibov"] - alinhado["cdi"]).mean()) * DIAS_UTEIS_ANO

    return {
        "ret_mes": retorno_entre(indice, fim - pd.offsets.MonthEnd(1)),
        "ret_ano": retorno_entre(indice, pd.Timestamp(fim.year - 1, 12, 31)),
        "ret_12m": retorno_entre(indice, fim - pd.DateOffset(months=12)),
        "ret_periodo": indice.iloc[-1] - 1,
        "vol_anual": vol,
        "drawdown_max": drawdown_maximo(indice),
        "sharpe": excesso.mean() / excesso.std() * np.sqrt(DIAS_UTEIS_ANO) if excesso.std() > 0 else np.nan,
        "beta_ibov": beta,
        "alfa_anual": alfa,
    }


def dados_cadastrais(dados: pd.DataFrame) -> dict:
    """PL, cotistas e captação líquida em 12 meses (somando classe e subclasses)."""
    ultimo_dia = dados["DT_COMPTC"].max()
    hoje = dados[dados["DT_COMPTC"] == ultimo_dia]
    ultimos_12m = dados[dados["DT_COMPTC"] > ultimo_dia - pd.DateOffset(months=12)]
    return {
        "pl_mi": hoje["VL_PATRIM_LIQ"].sum() / 1e6,
        "cotistas": int(hoje["NR_COTST"].sum()),
        "captacao_liq_12m_mi": (ultimos_12m["CAPTC_DIA"] - ultimos_12m["RESG_DIA"]).sum() / 1e6,
    }


def main() -> None:
    config = carregar_config()
    base = carregar_base()
    inicio = base["DT_COMPTC"].min().strftime("%Y-%m-%d")
    fim = base["DT_COMPTC"].max().strftime("%Y-%m-%d")

    # Benchmarks. A taxa CDI de um dia remunera até o dia seguinte, por isso o shift(1).
    taxa_cdi = baixar_cdi(inicio, fim)
    ret_cdi = taxa_cdi.shift(1).loc[inicio:].iloc[1:]
    ret_ibov = baixar_ibovespa(inicio, fim).pct_change().dropna()

    linhas, cotas, alertas = [], {}, []
    for fundo in config["fundos"]:
        nome = fundo["nome"]
        dados = base[base["NOME"] == nome]
        if dados.empty:
            print(f"! Sem dados para {nome}, pulando.")
            continue

        ret, trocas = retornos_fundo(dados)
        ret = aplicar_ajustes(ret, nome, config)
        for data in trocas:
            print(f"  {nome}: troca de série em {data.date()} (migração de classe/subclasse)")
        for data, valor in ret[ret.abs() > LIMITE_ALERTA].items():
            alertas.append(f"  {nome}: {valor:+.1%} em {data.date()}")

        linhas.append({"nome": nome, **calcular_metricas(ret, ret_cdi, ret_ibov), **dados_cadastrais(dados)})
        cotas[nome] = (1 + ret).cumprod()

    for nome, ret in [("CDI", ret_cdi), ("Ibovespa", ret_ibov)]:
        linhas.append({"nome": nome, **calcular_metricas(ret, ret_cdi, ret_ibov)})
        cotas[nome] = (1 + ret).cumprod()

    metricas = pd.DataFrame(linhas).set_index("nome")
    pd.DataFrame(cotas).to_csv(ARQUIVO_COTAS)
    metricas.to_csv(ARQUIVO_METRICAS)

    if alertas:
        print(f"\nALERTAS: variações diárias acima de ±{LIMITE_ALERTA:.0%} (conferir eventos):")
        print("\n".join(alertas))

    pct = ["ret_mes", "ret_ano", "ret_12m", "ret_periodo", "vol_anual", "drawdown_max", "alfa_anual"]
    tabela = metricas.copy()
    tabela[pct] = (tabela[pct] * 100).round(1)
    tabela[["sharpe", "beta_ibov"]] = tabela[["sharpe", "beta_ibov"]].round(2)
    tabela[["pl_mi", "captacao_liq_12m_mi"]] = tabela[["pl_mi", "captacao_liq_12m_mi"]].round(1)
    tabela = tabela.sort_values("ret_12m", ascending=False)

    print(f"\nMétricas de {inicio} a {fim} (retornos e risco em %):\n")
    with pd.option_context("display.width", 250, "display.max_columns", None):
        print(tabela.to_string())
    print(f"\nSalvo em {ARQUIVO_METRICAS} e {ARQUIVO_COTAS}")


if __name__ == "__main__":
    main()