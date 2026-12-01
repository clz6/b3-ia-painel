import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go

st.set_page_config(page_title="B3 IA 3.0 | PETR4", page_icon="📈", layout="wide")
CAPITAL = 500.0

st.title("🤖 B3 IA 3.0 — PETR4")
st.caption("Laboratório educativo de backtest • 12 meses • sem conexão com corretora")

st.sidebar.header("Configurações")
periodo = st.sidebar.selectbox("Histórico", ["1y", "2y", "5y"], index=0)
custo_pct = st.sidebar.number_input("Custo hipotético por lado (%)", 0.0, 2.0, 0.03, 0.01)
custo = custo_pct / 100
st.sidebar.write("Capital fictício: R$ 500,00")

@st.cache_data(ttl=1800)
def carregar(periodo):
    df = yf.download("PETR4.SA", period=periodo, interval="1d",
                     auto_adjust=True, progress=False)
    if df.empty:
        return df
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.dropna(subset=["Open", "Close"]).copy()

def backtest(dados, curta, longa, taxa):
    d = dados.copy()
    d["MM curta"] = d["Close"].rolling(curta).mean()
    d["MM longa"] = d["Close"].rolling(longa).mean()
    # Sinal do fechamento aplicado somente na abertura do pregão seguinte
    d["Posição"] = (d["MM curta"] > d["MM longa"]).astype(int).shift(1).fillna(0)

    caixa, acoes, custos, eventos, patrimonio = CAPITAL, 0, 0.0, [], []
    for data, linha in d.iterrows():
        preco = float(linha["Open"])
        sinal = int(linha["Posição"])
        if sinal == 1 and acoes == 0:
            qtd = int(caixa / (preco * (1 + taxa)))
            if qtd > 0:
                bruto = qtd * preco
                custo_op = bruto * taxa
                caixa -= bruto + custo_op
                custos += custo_op
                acoes = qtd
                eventos.append([data.date().isoformat(), "Compra", qtd, preco, custo_op])
        elif sinal == 0 and acoes > 0:
            bruto = acoes * preco
            custo_op = bruto * taxa
            caixa += bruto - custo_op
            custos += custo_op
            eventos.append([data.date().isoformat(), "Venda", acoes, preco, custo_op])
            acoes = 0
        patrimonio.append(caixa + acoes * float(linha["Close"]))

    d["Patrimônio"] = patrimonio
    pico = d["Patrimônio"].cummax()
    drawdown = (d["Patrimônio"] / pico - 1) * 100
    final = float(d["Patrimônio"].iloc[-1])
    retornos = d["Patrimônio"].pct_change().dropna()
    volatilidade = float(retornos.std() * (252 ** 0.5) * 100) if len(retornos) > 1 else 0.0

    p0, p1 = float(d["Open"].iloc[0]), float(d["Close"].iloc[-1])
    qtd_bh = int(CAPITAL / (p0 * (1 + taxa)))
    caixa_bh = CAPITAL - qtd_bh * p0 * (1 + taxa)
    benchmark = caixa_bh + qtd_bh * p1 * (1 - taxa)

    hist = pd.DataFrame(eventos, columns=["Data", "Operação", "Quantidade", "Preço", "Custo estimado"])
    return d, hist, final, custos, float(drawdown.min()), volatilidade, benchmark

if st.button("🔄 Atualizar cotações"):
    st.cache_data.clear()

try:
    dados = carregar(periodo)
    if dados.empty or len(dados) < 55:
        st.error("Dados insuficientes ou fonte indisponível. Tente novamente mais tarde.")
        st.stop()

    st.info(f"Dados recebidos: {dados.index.min().date()} até {dados.index.max().date()} • {len(dados)} pregões.")
    st.warning("Simulação educativa. Não envia ordens nem se conecta a corretoras. Dados e resultados podem conter limitações.")

    configuracoes = {"Médias 5/20": (5, 20), "Médias 10/50": (10, 50)}
    resultados = {}
    for nome, (curta, longa) in configuracoes.items():
        resultados[nome] = backtest(dados, curta, longa, custo)

    escolha = st.selectbox("Estratégia para detalhar", list(configuracoes))
    d, hist, final, custos, dd, vol, benchmark = resultados[escolha]
    retorno = (final / CAPITAL - 1) * 100
    retorno_bh = (benchmark / CAPITAL - 1) * 100

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Capital inicial", "R$ 500,00")
    c2.metric("Patrimônio final", f"R$ {final:.2f}", f"{final-CAPITAL:+.2f} R$")
    c3.metric("Retorno", f"{retorno:.2f}%")
    c4.metric("Drawdown máximo", f"{dd:.2f}%")

    st.subheader("Comparação das estratégias")
    linhas = []
    for nome, res in resultados.items():
        rd, rh, rf, rc, rdd, rv, rb = res
        linhas.append({"Estratégia": nome, "Patrimônio final (R$)": round(rf, 2),
                       "Retorno (%)": round((rf/CAPITAL-1)*100, 2),
                       "Drawdown (%)": round(rdd, 2), "Execuções": len(rh),
                       "Custos (R$)": round(rc, 2)})
    linhas.append({"Estratégia": "Comprar e manter", "Patrimônio final (R$)": round(benchmark, 2),
                   "Retorno (%)": round(retorno_bh, 2), "Drawdown (%)": None,
                   "Execuções": 1, "Custos (R$)": None})
    st.dataframe(pd.DataFrame(linhas), use_container_width=True, hide_index=True)

    st.subheader("Evolução do patrimônio")
    fig = go.Figure()
    for nome, res in resultados.items():
        rd = res[0]
        fig.add_trace(go.Scatter(x=rd.index, y=rd["Patrimônio"], name=nome))
    fig.add_hline(y=CAPITAL, line_dash="dash", annotation_text="Capital inicial")
    fig.update_layout(xaxis_title="Data", yaxis_title="Patrimônio (R$)", hovermode="x unified")
    st.plotly_chart(fig, use_container_width=True)

    a, b, c = st.columns(3)
    a.metric("Comprar e manter", f"R$ {benchmark:.2f}", f"{retorno_bh:.2f}%")
    b.metric("Custos hipotéticos", f"R$ {custos:.2f}")
    c.metric("Volatilidade anualizada estimada", f"{vol:.2f}%")

    st.subheader("Histórico de operações")
    if hist.empty:
        st.info("Nenhuma operação gerada nesta estratégia.")
    else:
        st.dataframe(hist, use_container_width=True, hide_index=True)

    st.subheader("Últimos pregões e indicadores")
    st.dataframe(d[["Close", "MM curta", "MM longa", "Posição", "Patrimônio"]].tail(20),
                 use_container_width=True)
    st.download_button("⬇️ Baixar resultados em CSV", d.to_csv().encode("utf-8-sig"),
                       "b3_ia_petr4_backtest.csv", "text/csv")

    st.caption("Limitações: custo simplificado; sem modelagem completa de spread, slippage, liquidez, impostos e emolumentos. Backtest histórico não prevê resultados futuros.")
except Exception as erro:
    st.error(f"Não foi possível concluir a análise: {erro}")
    st.info("Verifique a conexão e tente novamente.")
