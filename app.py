import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go

CAPITAL = 500.0

st.set_page_config(
    page_title="B3 IA 4.0",
    page_icon="🤖",
    layout="wide"
)

st.title("🤖 B3 IA 4.0 — Inteligência de Mercado")
st.caption("Laboratório educativo • Indicadores técnicos • Backtest histórico")

# CONFIGURAÇÕES
st.sidebar.header("Configurações")

periodo = st.sidebar.selectbox(
    "Período histórico",
    ["1y", "2y", "5y"],
    index=0
)

ativos = st.sidebar.multiselect(
    "Ativos para comparar",
    ["PETR4.SA", "VALE3.SA", "ITUB4.SA"],
    default=["PETR4.SA", "VALE3.SA", "ITUB4.SA"]
)

ticker = st.sidebar.selectbox(
    "Ativo principal",
    ["PETR4.SA", "VALE3.SA", "ITUB4.SA"]
)

custo_pct = st.sidebar.number_input(
    "Custo hipotético por lado (%)",
    min_value=0.0,
    max_value=2.0,
    value=0.03,
    step=0.01
)

custo = custo_pct / 100

st.sidebar.info("Capital fictício: R$ 500,00")

# CARREGAR COTAÇÕES
@st.cache_data(ttl=1800)
def carregar(ativo, periodo):
    df = yf.download(
        ativo,
        period=periodo,
        interval="1d",
        auto_adjust=True,
        progress=False
    )

    if df.empty:
        return df

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    return df.dropna(subset=["Open", "Close"]).copy()


# INDICADORES
def indicadores(df):
    d = df.copy()

    # Médias móveis
    d["MM5"] = d["Close"].rolling(5).mean()
    d["MM20"] = d["Close"].rolling(20).mean()
    d["MM50"] = d["Close"].rolling(50).mean()

    # RSI
    delta = d["Close"].diff()
    ganho = delta.clip(lower=0)
    perda = -delta.clip(upper=0)

    media_ganho = ganho.ewm(
        alpha=1/14, min_periods=14, adjust=False
    ).mean()

    media_perda = perda.ewm(
        alpha=1/14, min_periods=14, adjust=False
    ).mean()

    rs = media_ganho / media_perda.replace(0, float("nan"))
    d["RSI"] = 100 - (100 / (1 + rs))

    d.loc[(media_perda == 0) & (media_ganho > 0), "RSI"] = 100
    d.loc[(media_perda == 0) & (media_ganho == 0), "RSI"] = 50

    # MACD
    ema12 = d["Close"].ewm(span=12, adjust=False).mean()
    ema26 = d["Close"].ewm(span=26, adjust=False).mean()

    d["MACD"] = ema12 - ema26
    d["Sinal MACD"] = d["MACD"].ewm(
        span=9, adjust=False
    ).mean()

    d["Histograma MACD"] = d["MACD"] - d["Sinal MACD"]

    # Bandas de Bollinger
    d["Banda média"] = d["Close"].rolling(20).mean()
    desvio = d["Close"].rolling(20).std()

    d["Banda superior"] = d["Banda média"] + 2 * desvio
    d["Banda inferior"] = d["Banda média"] - 2 * desvio

    return d


# BACKTEST
def backtest(d):
    x = d.copy()

    x["Posição"] = (
        (x["MM5"] > x["MM20"]).astype(int).shift(1).fillna(0)
    )

    caixa = CAPITAL
    acoes = 0
    eventos = []
    patrimonio = []
    custos_total = 0.0

    for data, linha in x.iterrows():
        preco = float(linha["Open"])
        sinal = int(linha["Posição"])

        if sinal == 1 and acoes == 0:
            qtd = int(caixa / (preco * (1 + custo)))

            if qtd > 0:
                bruto = qtd * preco
                taxa = bruto * custo

                caixa -= bruto + taxa
                custos_total += taxa
                acoes = qtd

                eventos.append({
                    "Data": data.date().isoformat(),
                    "Operação": "Compra simulada",
                    "Quantidade": qtd,
                    "Preço": round(preco, 2),
                    "Custo": round(taxa, 2)
                })

        elif sinal == 0 and acoes > 0:
            bruto = acoes * preco
            taxa = bruto * custo

            caixa += bruto - taxa
            custos_total += taxa

            eventos.append({
                "Data": data.date().isoformat(),
                "Operação": "Venda simulada",
                "Quantidade": acoes,
                "Preço": round(preco, 2),
                "Custo": round(taxa, 2)
            })

            acoes = 0

        patrimonio.append(
            caixa + acoes * float(linha["Close"])
        )

    x["Patrimônio"] = patrimonio

    pico = x["Patrimônio"].cummax()
    drawdown = (x["Patrimônio"] / pico - 1) * 100

    final = float(x["Patrimônio"].iloc[-1])

    return (
        x,
        pd.DataFrame(eventos),
        final,
        custos_total,
        float(drawdown.min())
    )


# ATUALIZAÇÃO
if st.button("🔄 Atualizar cotações"):
    st.cache_data.clear()
    st.rerun()

try:
    dados = carregar(ticker, periodo)

    if dados.empty or len(dados) < 55:
        st.error("Dados insuficientes. Tente novamente.")
        st.stop()

    d = indicadores(dados)

    st.info(
        f"Dados: {d.index.min().date()} até "
        f"{d.index.max().date()} • {len(d)} pregões"
    )

    st.warning(
        "Simulação educativa. Indicadores técnicos não garantem "
        "resultados futuros. Nenhuma ordem é enviada."
    )

    # MÉTRICAS
    resultado, historico, final, custos, dd = backtest(d)

    retorno = (final / CAPITAL - 1) * 100

    a, b, c = st.columns(3)

    a.metric("Capital inicial", f"R$ {CAPITAL:.2f}")
    b.metric(
        "Patrimônio final",
        f"R$ {final:.2f}",
        f"{retorno:+.2f}%"
    )
    c.metric("Drawdown máximo", f"{dd:.2f}%")

    # RSI
    st.subheader("📊 RSI — Força relativa")

    rsi_atual = float(d["RSI"].iloc[-1])

    st.metric("RSI atual", f"{rsi_atual:.2f}")

    if rsi_atual >= 70:
        st.warning("RSI em região tradicionalmente considerada elevada.")
    elif rsi_atual <= 30:
        st.warning("RSI em região tradicionalmente considerada baixa.")
    else:
        st.info("RSI dentro da faixa intermediária.")

    fig_rsi = go.Figure()

    fig_rsi.add_trace(go.Scatter(
        x=d.index,
        y=d["RSI"],
        name="RSI"
    ))

    fig_rsi.add_hline(y=70, line_dash="dash")
    fig_rsi.add_hline(y=30, line_dash="dash")

    fig_rsi.update_layout(
        yaxis_title="RSI",
        xaxis_title="Data"
    )

    st.plotly_chart(fig_rsi, use_container_width=True)

    # MACD
    st.subheader("📈 MACD")

    fig_macd = go.Figure()

    fig_macd.add_trace(go.Scatter(
        x=d.index,
        y=d["MACD"],
        name="MACD"
    ))

    fig_macd.add_trace(go.Scatter(
        x=d.index,
        y=d["Sinal MACD"],
        name="Linha de sinal"
    ))

    fig_macd.update_layout(
        xaxis_title="Data",
        yaxis_title="MACD"
    )

    st.plotly_chart(fig_macd, use_container_width=True)

    # BOLLINGER
    st.subheader("📉 Bandas de Bollinger")

    fig_boll = go.Figure()

    fig_boll.add_trace(go.Scatter(
        x=d.index,
        y=d["Close"],
        name="Preço"
    ))

    fig_boll.add_trace(go.Scatter(
        x=d.index,
        y=d["Banda superior"],
        name="Banda superior"
    ))

    fig_boll.add_trace(go.Scatter(
        x=d.index,
        y=d["Banda média"],
        name="Média"
    ))

    fig_boll.add_trace(go.Scatter(
        x=d.index,
        y=d["Banda inferior"],
        name="Banda inferior"
    ))

    fig_boll.update_layout(
        xaxis_title="Data",
        yaxis_title="Preço (R$)"
    )

    st.plotly_chart(fig_boll, use_container_width=True)

    # SINAL EDUCATIVO
    st.subheader("🤖 Leitura técnica educativa")

    ultima = d.iloc[-1]

    pontos = 0

    if ultima["MM5"] > ultima["MM20"]:
        pontos += 1

    if ultima["MACD"] > ultima["Sinal MACD"]:
        pontos += 1

    if 30 < ultima["RSI"] < 70:
        pontos += 1

    if pontos == 3:
        leitura = "Conjunto de indicadores favorável"
    elif pontos == 0:
        leitura = "Conjunto de indicadores desfavorável"
    else:
        leitura = "Indicadores mistos — aguardar confirmação"

    st.info(leitura)

    st.caption(
        "Essa classificação é apenas didática. "
        "Não representa recomendação de investimento."
    )

    # COMPARAÇÃO DE ATIVOS
    st.subheader("🏦 Comparação de ativos")

    comparacao = []

    for ativo in ativos:
        try:
            ativo_df = carregar(ativo, periodo)

            if ativo_df.empty:
                continue

            preco_inicial = float(ativo_df["Close"].iloc[0])
            preco_final = float(ativo_df["Close"].iloc[-1])

            variacao = (
                preco_final / preco_inicial - 1
            ) * 100

            comparacao.append({
                "Ativo": ativo.replace(".SA", ""),
                "Preço atual": round(preco_final, 2),
                "Variação histórica (%)": round(variacao, 2)
            })

        except Exception:
            continue

    if comparacao:
        st.dataframe(
            pd.DataFrame(comparacao),
            use_container_width=True,
            hide_index=True
        )

    # EVOLUÇÃO DO PATRIMÔNIO
    st.subheader("💰 Evolução do patrimônio")

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=resultado.index,
        y=resultado["Patrimônio"],
        name="Estratégia 5/20"
    ))

    fig.add_hline(
        y=CAPITAL,
        line_dash="dash",
        annotation_text="Capital inicial"
    )

    fig.update_layout(
        xaxis_title="Data",
        yaxis_title="Patrimônio (R$)",
        hovermode="x unified"
    )

    st.plotly_chart(fig, use_container_width=True)

    # HISTÓRICO
    st.subheader("📋 Histórico de operações")

    if historico.empty:
        st.info("Nenhuma operação simulada.")
    else:
        st.dataframe(
            historico,
            use_container_width=True,
            hide_index=True
        )

    st.subheader("Últimos pregões")

    colunas = [
        "Close", "MM5", "MM20", "MM50",
        "RSI", "MACD", "Sinal MACD",
        "Banda superior", "Banda inferior",
        "Patrimônio"
    ]

    st.dataframe(
        resultado[colunas].tail(20),
        use_container_width=True
    )

    # DOWNLOAD
    st.download_button(
        "⬇️ Baixar relatório CSV",
        resultado.to_csv().encode("utf-8-sig"),
        "b3_ia_4_resultados.csv",
        "text/csv"
    )

    st.caption(
        "B3 IA 4.0 • Projeto educativo • "
        "Backtest não prevê resultados futuros. "
        "Custos, liquidez, impostos, spread e slippage "
        "não estão integralmente modelados."
    )

except Exception as erro:
    st.error(f"Erro na análise: {erro}")
    st.info("Verifique a conexão e tente novamente.")
