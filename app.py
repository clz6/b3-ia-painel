import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go

st.set_page_config(page_title="B3 IA | Simulador PETR4", page_icon="📈", layout="wide")
CAPITAL = 500.0
CUSTO = 0.0003  # hipótese de custo por lado; ajuste antes de qualquer estudo sério

st.title("🤖 B3 IA — Simulador PETR4")
st.caption("Backtest educativo • dados históricos • sem conexão com corretora")

periodo = st.sidebar.selectbox("Período histórico", ["3mo", "6mo", "1y"], index=0)
curta = st.sidebar.slider("Média móvel curta (dias)", 3, 15, 5)
longa = st.sidebar.slider("Média móvel longa (dias)", 10, 50, 20)
custo = st.sidebar.number_input("Custo hipotético por lado (%)", min_value=0.0, max_value=2.0, value=0.03, step=0.01) / 100
st.sidebar.info("Capital fictício: R$ 500. Nenhuma ordem real é enviada.")

@st.cache_data(ttl=1800)
def buscar(period):
    x = yf.download("PETR4.SA", period=period, interval="1d", auto_adjust=True, progress=False)
    if x.empty:
        return x
    if isinstance(x.columns, pd.MultiIndex):
        x.columns = x.columns.get_level_values(0)
    return x.dropna(subset=["Open", "Close"])

def simular(dados, n_curta, n_longa, fee):
    d = dados.copy()
    d["MM curta"] = d["Close"].rolling(n_curta).mean()
    d["MM longa"] = d["Close"].rolling(n_longa).mean()
    # Sinal conhecido no fechamento só é aplicado na abertura do pregão seguinte
    d["Posição"] = (d["MM curta"] > d["MM longa"]).astype(int).shift(1).fillna(0)

    caixa, qtd, custos, n_ops = CAPITAL, 0, 0.0, 0
    curva, eventos = [], []
    for data, row in d.iterrows():
        px_open = float(row["Open"])
        pos = int(row["Posição"])
        if pos == 1 and qtd == 0:
            compra_qtd = int(caixa / (px_open * (1 + fee)))
            if compra_qtd:
                valor = compra_qtd * px_open
                taxa = valor * fee
                caixa -= valor + taxa
                custos += taxa
                qtd = compra_qtd
                n_ops += 1
                eventos.append([data.date(), "Compra", compra_qtd, px_open, taxa])
        elif pos == 0 and qtd > 0:
            valor = qtd * px_open
            taxa = valor * fee
            caixa += valor - taxa
            custos += taxa
            eventos.append([data.date(), "Venda", qtd, px_open, taxa])
            qtd = 0
            n_ops += 1
        curva.append(caixa + qtd * float(row["Close"]))

    d["Patrimônio"] = curva
    peak = d["Patrimônio"].cummax()
    dd = (d["Patrimônio"] / peak - 1) * 100
    # Benchmark de comprar na primeira abertura e manter até o último fechamento
    p0, p1 = float(d["Open"].iloc[0]), float(d["Close"].iloc[-1])
    bh_q = int(CAPITAL / (p0 * (1 + fee)))
    bh_cash = CAPITAL - bh_q * p0 * (1 + fee)
    bh_final = bh_cash + bh_q * p1 * (1 - fee)
    ev = pd.DataFrame(eventos, columns=["Data", "Operação", "Quantidade", "Preço", "Custo estimado"])
    return d, ev, custos, n_ops, float(dd.min()), bh_final

if st.button("🔄 Atualizar cotações"):
    st.cache_data.clear()

try:
    dados = buscar(periodo)
    if dados.empty or len(dados) < longa + 2:
        st.error("Não há dados suficientes para este período ou a fonte não respondeu. Tente novamente mais tarde.")
        st.stop()

    d, eventos, custos, ops, max_dd, bh = simular(dados, curta, longa, custo)
    final = float(d["Patrimônio"].iloc[-1])
    lucro = final - CAPITAL
    retorno = (final / CAPITAL - 1) * 100
    benchmark_ret = (bh / CAPITAL - 1) * 100

    a, b, c, e = st.columns(4)
    a.metric("Capital inicial", "R$ 500,00")
    b.metric("Patrimônio final", f"R$ {final:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
             f"{lucro:+.2f}".replace(".", ",") + " R$")
    c.metric("Retorno da estratégia", f"{retorno:.2f}%")
    e.metric("Drawdown máximo", f"{max_dd:.2f}%")

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d.index, y=d["Patrimônio"], name="Estratégia", mode="lines"))
    fig.add_hline(y=CAPITAL, line_dash="dash", annotation_text="Capital inicial")
    fig.update_layout(title="Evolução do patrimônio simulado", xaxis_title="Data", yaxis_title="R$", hovermode="x unified")
    st.plotly_chart(fig, use_container_width=True)

    left, right = st.columns(2)
    left.metric("Comprar e manter", f"R$ {bh:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
                f"{benchmark_ret:.2f}%")
    right.metric("Custos hipotéticos", f"R$ {custos:.2f}".replace(".", ","))
    st.metric("Número de execuções (compras + vendas)", ops)

    st.subheader("Histórico de operações")
    if eventos.empty:
        st.info("Nenhuma operação foi gerada pelos parâmetros escolhidos.")
    else:
        st.dataframe(eventos, use_container_width=True, hide_index=True)

    st.subheader("Últimos pregões e indicadores")
    st.dataframe(d[["Close", "MM curta", "MM longa", "Posição", "Patrimônio"]].tail(15), use_container_width=True)

    st.download_button("⬇️ Baixar dados e resultados (CSV)", d.to_csv().encode("utf-8-sig"),
                       file_name="petr4_backtest.csv", mime="text/csv")

    st.warning("Simulação educativa, não recomendação. Custos são simplificados; impostos, spread, liquidez, slippage e eventos corporativos podem não estar totalmente refletidos. Backtest não prevê resultados futuros.")
except Exception as ex:
    st.error(f"Falha ao carregar ou calcular: {ex}")
    st.info("Verifique a conexão com a internet e tente novamente.")
