"""Benchmarks: CDI (Banco Central) e Ibovespa (Yahoo Finance)."""

from pathlib import Path

import pandas as pd
import requests

PASTA_BRUTOS = Path(__file__).resolve().parent.parent / "dados" / "brutos"
URL_SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
CODIGO_CDI = 12  # CDI diário, em % ao dia


def _cache(nome: str, inicio: str, fim: str) -> Path:
    return PASTA_BRUTOS / f"{nome}_{inicio}_{fim}.csv"


def baixar_cdi(inicio: str, fim: str) -> pd.Series:
    """Taxa CDI diária (em decimal, ex.: 0.0005 = 0,05% ao dia), indexada pela data."""
    arquivo = _cache("cdi", inicio, fim)
    if arquivo.exists():
        return pd.read_csv(arquivo, index_col=0, parse_dates=True)["cdi"]

    params = {
        "formato": "json",
        "dataInicial": pd.Timestamp(inicio).strftime("%d/%m/%Y"),
        "dataFinal": pd.Timestamp(fim).strftime("%d/%m/%Y"),
    }
    print("Baixando CDI do Banco Central ...")
    resposta = requests.get(URL_SGS.format(codigo=CODIGO_CDI), params=params, timeout=60)
    resposta.raise_for_status()

    df = pd.DataFrame(resposta.json())
    serie = pd.Series(
        pd.to_numeric(df["valor"]).values / 100,
        index=pd.to_datetime(df["data"], format="%d/%m/%Y"),
        name="cdi",
    )
    PASTA_BRUTOS.mkdir(parents=True, exist_ok=True)
    serie.to_csv(arquivo)
    return serie


def baixar_ibovespa(inicio: str, fim: str) -> pd.Series:
    """Pontos de fechamento do Ibovespa, indexados pela data."""
    arquivo = _cache("ibovespa", inicio, fim)
    if arquivo.exists():
        return pd.read_csv(arquivo, index_col=0, parse_dates=True)["ibovespa"]

    import yfinance as yf  # importado aqui para só ser exigido quando necessário

    print("Baixando Ibovespa do Yahoo Finance ...")
    fim_exclusivo = (pd.Timestamp(fim) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    historico = yf.Ticker("^BVSP").history(start=inicio, end=fim_exclusivo, auto_adjust=False)
    if historico.empty:
        raise RuntimeError("O Yahoo Finance não devolveu dados do Ibovespa.")

    serie = historico["Close"].rename("ibovespa")
    serie.index = serie.index.tz_localize(None).normalize()
    serie.index.name = "data"
    PASTA_BRUTOS.mkdir(parents=True, exist_ok=True)
    serie.to_csv(arquivo)
    return serie