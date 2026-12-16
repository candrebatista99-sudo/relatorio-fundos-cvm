"""App Streamlit: comparativo interativo de fundos de ações.

Rodar localmente:
    streamlit run app.py
"""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

PASTA_DADOS = Path(__file__).resolve().parent / "dados_app"
BENCHMARKS = ["CDI", "Ibovespa"]
DIAS_UTEIS_ANO = 252

# Cores fixas por fundo (no máximo 6 no gráfico) e benchmarks em tons neutros
PALETA = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
ESTILO_BENCH = {"CDI": dict(color="#9c9c9c", dash="dash"), "Ibovespa": dict(color="#666666", dash="solid")}

COLUNAS = {
    "ret_mes": "Mês (%)", "ret_ano": "Ano (%)", "ret_12m": "12 meses (%)", "ret_periodo": "Período (%)",
    "vol_anual": "Volatilidade a.a. (%)", "drawdown_max": "Drawdown máx. (%)", "sharpe": "Sharpe",
    "beta_ibov": "Beta (Ibov)", "alfa_anual": "Alfa a.a. (%)", "pl_mi": "PL (R$ mi)",
    "cotistas": "Cotistas", "captacao_liq_12m_mi": "Captação líq. 12m (R$ mi)",
}
EM_PCT = ["ret_mes", "ret_ano", "ret_12m", "ret_periodo", "vol_anual", "drawdown_max", "alfa_anual"]

st.set_page_config(page_title="Comparativo de fundos de ações", page_icon="📈", layout="wide")


@st.cache_data
def carregar() -> tuple[pd.DataFrame, pd.DataFrame]:
    metricas = pd.read_csv(PASTA_DADOS / "metricas.csv", index_col="nome")
    cotas = pd.read_csv(PASTA_DADOS / "cotas_ajustadas.csv", index_col=0, parse_dates=True)
    return metricas, cotas


def pct(valor: float) -> str:
    return f"{valor:.1%}".replace(".", ",")


def cores_estaveis(selecionados: list) -> dict:
    """Cada fundo mantém sua cor enquanto estiver selecionado, mesmo que outros saiam."""
    registro = st.session_state.setdefault("cores", {})
    for nome in list(registro):
        if nome not in selecionados:
            del registro[nome]
    livres = [c for c in PALETA if c not in registro.values()]
    for nome in selecionados:
        if nome not in registro:
            registro[nome] = livres.pop(0)
    return registro


def layout_base(fig: go.Figure, titulo_y: str) -> go.Figure:
    fig.update_layout(
        height=480, margin=dict(l=10, r=10, t=30, b=10), hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        yaxis=dict(title=titulo_y, tickformat=".0%", zeroline=True),
        xaxis=dict(tickformat="%m/%y", hoverformat="%d/%m/%Y"),
        separators=",.",
    )
    return fig


def posicoes_rotulos(pontos: pd.DataFrame) -> dict:
    """Evita rótulos sobrepostos: se há um vizinho muito próximo, um rótulo vai acima e o outro abaixo."""
    escala_x = (pontos["vol"].max() - pontos["vol"].min()) or 1
    escala_y = (pontos["ret"].max() - pontos["ret"].min()) or 1
    posicoes = {}
    for nome, p in pontos.iterrows():
        vizinhos = pontos.drop(index=nome)
        perto = vizinhos[((vizinhos["vol"] - p["vol"]).abs() / escala_x < 0.15)
                         & ((vizinhos["ret"] - p["ret"]).abs() / escala_y < 0.06)]
        if perto.empty:
            posicoes[nome] = "middle right"
        else:
            posicoes[nome] = "top right" if p["ret"] >= perto["ret"].max() else "bottom right"
    return posicoes


metricas, cotas = carregar()
fundos = [n for n in metricas.sort_values("ret_12m", ascending=False).index if n not in BENCHMARKS]
inicio, fim = cotas.index[0], cotas.index[-1]

# ----------------------------------------------------------------------------
st.title("Comparativo de fundos de ações")
st.caption(
    f"Dados de {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}. Fontes: CVM (informe diário), Banco Central (CDI) "
    "e Yahoo Finance (Ibovespa). Retornos pela cota, líquidos de taxas e brutos de impostos. "
    "Não é recomendação de investimento."
)

ret12 = metricas["ret_12m"]
acima_cdi = [f for f in fundos if ret12[f] > ret12.get("CDI", float("nan"))]
c1, c2, c3, c4 = st.columns(4)
c1.metric("CDI em 12 meses", pct(ret12["CDI"]))
c2.metric("Ibovespa em 12 meses", pct(ret12["Ibovespa"]))
c3.metric(f"Melhor fundo: {fundos[0]}", pct(ret12[fundos[0]]))
c4.metric("Fundos acima do CDI em 12 meses", f"{len(acima_cdi)} de {len(fundos)}")

aba_resumo, aba_rent, aba_risco = st.tabs(["Resumo", "Rentabilidade acumulada", "Risco x retorno"])

# ----------------------------------------------------------------------------
with aba_resumo:
    tabela = metricas.loc[fundos + [b for b in BENCHMARKS if b in metricas.index], list(COLUNAS)].copy()
    tabela[EM_PCT] = tabela[EM_PCT] * 100
    tabela = tabela.rename(columns=COLUNAS)
    tabela.index.name = "Fundo"
    formatos = {c: st.column_config.NumberColumn(format="%.1f") for c in tabela.columns}
    formatos.update({
        "Sharpe": st.column_config.NumberColumn(format="%.2f"),
        "Beta (Ibov)": st.column_config.NumberColumn(format="%.2f"),
        "Cotistas": st.column_config.NumberColumn(format="%d"),
    })
    st.dataframe(tabela, column_config=formatos, width="stretch", height=460)
    st.caption("Ordenado pelo retorno em 12 meses. Clique no nome de uma coluna para reordenar.")

# ----------------------------------------------------------------------------
with aba_rent:
    col_a, col_b = st.columns([2, 1])
    escolhidos = col_a.multiselect(
        "Fundos no gráfico (até 6)", fundos, default=fundos[:3], max_selections=len(PALETA)
    )
    datas = col_b.slider(
        "Período", min_value=inicio.date(), max_value=fim.date(),
        value=(inicio.date(), fim.date()), format="DD/MM/YYYY",
    )
    trecho = cotas.loc[str(datas[0]):str(datas[1])].ffill()

    if len(trecho) < 2:
        st.info("Escolha um período maior.")
    else:
        acumulado = trecho / trecho.iloc[0] - 1  # rebase: começa em 0% na data inicial escolhida
        cores = cores_estaveis(escolhidos)
        fig = go.Figure()
        for nome in BENCHMARKS:
            if nome in acumulado:
                fig.add_trace(go.Scatter(x=acumulado.index, y=acumulado[nome], name=nome,
                                         line=dict(width=1.5, **ESTILO_BENCH[nome]),
                                         hovertemplate="%{y:.1%}"))
        for nome in escolhidos:
            fig.add_trace(go.Scatter(x=acumulado.index, y=acumulado[nome], name=nome,
                                     line=dict(width=2.5, color=cores[nome]), hovertemplate="%{y:.1%}"))
        st.plotly_chart(layout_base(fig, "Retorno acumulado"), width="stretch")
        st.caption("O retorno é recalculado a partir da data inicial escolhida no período.")

# ----------------------------------------------------------------------------
with aba_risco:
    dias = cotas.notna().sum()
    ret_anual = cotas.ffill().iloc[-1] ** (DIAS_UTEIS_ANO / dias) - 1
    pontos = pd.DataFrame({"vol": metricas["vol_anual"], "ret": ret_anual}).dropna()

    posicoes = posicoes_rotulos(pontos)
    fig = go.Figure()
    for nome, linha in pontos.iterrows():
        bench = nome in BENCHMARKS
        fig.add_trace(go.Scatter(
            x=[linha["vol"]], y=[linha["ret"]], mode="markers+text", name=nome, text=[nome],
            textposition=posicoes[nome], showlegend=False,
            marker=dict(size=12, color=ESTILO_BENCH[nome]["color"] if bench else PALETA[0],
                        symbol="diamond" if bench else "circle", line=dict(width=2, color="white")),
            hovertemplate=f"<b>{nome}</b><br>Volatilidade: %{{x:.1%}}<br>Retorno a.a.: %{{y:.1%}}<extra></extra>",
        ))
    fig = layout_base(fig, "Retorno anualizado")
    fig.update_layout(hovermode="closest",
                      xaxis=dict(title="Volatilidade anualizada", tickformat=".0%", hoverformat=".1%",
                                 range=[-0.01, pontos["vol"].max() * 1.25]))
    st.plotly_chart(fig, width="stretch")
    st.caption("Período completo. Quanto mais para cima e para a esquerda, melhor a relação entre retorno e risco. "
               "Losangos são os benchmarks.")

st.divider()
st.caption("Código e metodologia no GitHub: projeto relatorio-fundos-cvm.")