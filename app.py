import hmac
import urllib.parse
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
from supabase import create_client

from config import APP_NAME

DONA = "Eunides"
FORMAS = ["Pix", "Cartão", "Dinheiro", "Transferência"]
MESES = ["", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
         "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]

st.set_page_config(page_title=APP_NAME, page_icon="✂️", layout="centered")
st.markdown("""<style>
.block-container{max-width:760px;padding-top:1.5rem}
div[data-testid="stMetric"]{background:#faf7f5;border:1px solid #eee4de;border-radius:14px;padding:12px 14px}
.card{border:1px solid #eee4de;border-radius:14px;padding:10px 14px;margin-bottom:8px;background:#fff}
.hora{font-weight:700;color:#8a4b3c}
</style>""", unsafe_allow_html=True)


# ---------- utilidades ----------
def hoje() -> date:
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()

def brl(v) -> str:
    return f"R$ {float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def fone(txt) -> str:
    n = "".join(c for c in str(txt or "") if c.isdigit())
    return n if n.startswith("55") and len(n) >= 12 else ("55" + n if n else "")

def zap(tel, msg) -> str | None:
    f = fone(tel)
    return f"https://wa.me/{f}?text={urllib.parse.quote(msg)}" if f else None

def dia_br(d) -> str:
    return pd.to_datetime(d).strftime("%d/%m/%Y")


# ---------- banco ----------
@st.cache_resource
def banco():
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

@st.cache_data(ttl=20)
def ler(tabela: str) -> pd.DataFrame:
    return pd.DataFrame(banco().table(tabela).select("*").execute().data or [])

def gravar(tabela, dados):
    banco().table(tabela).insert(dados).execute()
    ler.clear()

def mudar(tabela, id_, dados):
    banco().table(tabela).update(dados).eq("id", id_).execute()
    ler.clear()

def apagar(tabela, id_):
    banco().table(tabela).delete().eq("id", id_).execute()
    ler.clear()

def aviso(msg):
    st.session_state["_aviso"] = msg
    st.rerun()


# ---------- login ----------
USER = str(st.secrets.get("LOGIN_USER", "")).strip().lower()
SENHA = str(st.secrets.get("LOGIN_PASSWORD", "")).strip()

if not st.session_state.get("ok"):
    st.title(f"✂️ {APP_NAME}")
    if not USER or not SENHA:
        st.error("Login não configurado: adicione LOGIN_USER e LOGIN_PASSWORD nos Secrets.")
        st.stop()
    with st.form("login"):
        u = st.text_input("Usuário")
        s = st.text_input("Senha", type="password")
        if st.form_submit_button("Entrar", use_container_width=True):
            if hmac.compare_digest(u.strip().lower().encode(), USER.encode()) and \
               hmac.compare_digest(s.strip().encode(), SENHA.encode()):
                st.session_state.ok = True
                st.rerun()
            st.error("Usuário ou senha incorretos.")
    st.stop()


# ---------- menu ----------
pagina = st.sidebar.radio("Menu", ["🏠 Hoje", "📅 Agenda", "💰 Caixa", "👥 Clientes"],
                          label_visibility="collapsed")
if st.sidebar.button("Sair"):
    st.session_state.clear()
    st.rerun()
if msg := st.session_state.pop("_aviso", None):
    st.success(msg)

clientes = ler("clientes")
servicos = ler("servicos")
lista_servicos = sorted(servicos["nome"].dropna().tolist()) if not servicos.empty else []


# ---------- HOJE ----------
if pagina == "🏠 Hoje":
    h = hoje()
    st.title(f"Olá, {DONA}! 👋")
    st.caption(f"{h.strftime('%d/%m/%Y')} · {MESES[h.month]}")

    vendas, gastos, agenda = ler("vendas"), ler("gastos"), ler("agenda")
    ini = h.replace(day=1).isoformat()
    fat = vendas[vendas["data"] >= ini]["valor"].sum() if not vendas.empty else 0
    gas = gastos[gastos["data"] >= ini]["valor"].sum() if not gastos.empty else 0
    c1, c2, c3 = st.columns(3)
    c1.metric("Faturado no mês", brl(fat))
    c2.metric("Gastos", brl(gas))
    c3.metric("Lucro", brl(fat - gas))

    st.subheader("Atendimentos de hoje")
    dia = agenda[(agenda["data"] == h.isoformat()) & (agenda["status"].isin(["agendado", "confirmado"]))] \
        if not agenda.empty else agenda
    if dia.empty:
        st.info("Nenhum atendimento pendente hoje. 🌿")
    for _, r in dia.sort_values("hora").iterrows():
        st.markdown(f"<div class='card'><span class='hora'>{str(r['hora'])[:5]}</span> · "
                    f"<b>{r['cliente']}</b><br>{r['servico']}</div>", unsafe_allow_html=True)
        a, b, c = st.columns(3)
        link = zap(r.get("telefone"), f"Oi, {r['cliente']}! Lembrete do seu horário hoje às {str(r['hora'])[:5]} no {APP_NAME}. 💇‍♀️")
        if link:
            a.link_button("💬 Lembrar", link, use_container_width=True)
        if b.button("✅ Concluir", key=f"ok{r['id']}", use_container_width=True):
            mudar("agenda", r["id"], {"status": "concluido"})
            aviso("Atendimento concluído. Lance o pagamento em 💰 Caixa.")
        if c.button("❌ Cancelar", key=f"no{r['id']}", use_container_width=True):
            mudar("agenda", r["id"], {"status": "cancelado"})
            aviso("Atendimento cancelado.")

    if not clientes.empty and "aniversario" in clientes:
        niver = clientes.dropna(subset=["aniversario"]).copy()
        niver["d"] = pd.to_datetime(niver["aniversario"], errors="coerce")
        prox = [r for _, r in niver.iterrows() if pd.notna(r["d"]) and
                0 <= (r["d"].replace(year=h.year).date() - h).days <= 7]
        if prox:
            st.subheader("🎂 Aniversários da semana")
            for r in prox:
                link = zap(r.get("whatsapp"), f"Parabéns, {r['nome']}! 🎉 Muita alegria e beleza! Com carinho, {APP_NAME}.")
                st.write(f"**{r['nome']}** · {r['d'].strftime('%d/%m')}" + (f" · [enviar parabéns]({link})" if link else ""))


# ---------- AGENDA ----------
elif pagina == "📅 Agenda":
    st.title("Agenda")
    agenda = ler("agenda")

    with st.expander("➕ Novo agendamento", expanded=True):
        nomes = ["(nova cliente)"] + (clientes["nome"].tolist() if not clientes.empty else [])
        with st.form("novo_ag", clear_on_submit=True):
            esc = st.selectbox("Cliente", nomes)
            novo = st.text_input("Nome (se for nova cliente)")
            tel = st.text_input("WhatsApp (se for nova cliente)")
            serv = st.selectbox("Serviço", lista_servicos + ["Outro"])
            outro = st.text_input("Qual serviço? (se escolheu Outro)")
            c1, c2 = st.columns(2)
            dt = c1.date_input("Data", hoje(), format="DD/MM/YYYY")
            hr = c2.time_input("Hora", value=None, step=900)
            obs = st.text_input("Observação")
            if st.form_submit_button("Agendar", use_container_width=True):
                nome = novo.strip() if esc == "(nova cliente)" else esc
                servico = outro.strip() if serv == "Outro" else serv
                if not nome or not servico or hr is None:
                    st.error("Preencha cliente, serviço e hora.")
                else:
                    hora = hr.strftime("%H:%M")
                    choque = not agenda.empty and (
                        (agenda["data"] == dt.isoformat()) & (agenda["hora"].astype(str).str[:5] == hora)
                        & (agenda["status"].isin(["agendado", "confirmado"]))).any()
                    if choque:
                        st.error("Já existe um atendimento nesse horário.")
                    else:
                        if esc == "(nova cliente)":
                            gravar("clientes", {"nome": nome, "whatsapp": fone(tel) or None})
                            cid, telefone = None, fone(tel)
                        else:
                            row = clientes[clientes["nome"] == esc].iloc[0]
                            cid, telefone = int(row["id"]), row.get("whatsapp") or ""
                        gravar("agenda", {"cliente_id": cid, "data": dt.isoformat(), "hora": hora,
                                          "cliente": nome, "telefone": fone(telefone) or None,
                                          "servico": servico, "profissional": DONA, "status": "agendado",
                                          "observacao": obs or None, "lembrete_enviado": False,
                                          "confirmacao_enviada": False})
                        aviso("Agendamento salvo! ✅")

    st.subheader("Próximos dias")
    prox = agenda[(agenda["data"] >= hoje().isoformat()) & (agenda["status"].isin(["agendado", "confirmado"]))] \
        if not agenda.empty else agenda
    if prox.empty:
        st.info("Nada agendado.")
    for d, grupo in prox.sort_values(["data", "hora"]).groupby("data"):
        st.markdown(f"**{dia_br(d)}**")
        for _, r in grupo.iterrows():
            a, b, c = st.columns([5, 1, 1])
            a.markdown(f"<span class='hora'>{str(r['hora'])[:5]}</span> · {r['cliente']} — {r['servico']}", unsafe_allow_html=True)
            if b.button("✅", key=f"ok{r['id']}", help="Concluir"):
                mudar("agenda", r["id"], {"status": "concluido"}); aviso("Concluído.")
            if c.button("❌", key=f"no{r['id']}", help="Cancelar"):
                mudar("agenda", r["id"], {"status": "cancelado"}); aviso("Cancelado.")


# ---------- CAIXA ----------
elif pagina == "💰 Caixa":
    st.title("Caixa")
    t1, t2, t3 = st.tabs(["Nova venda", "Novo gasto", "Histórico"])

    with t1:
        with st.form("venda", clear_on_submit=True):
            nomes = ["(avulso)"] + (clientes["nome"].tolist() if not clientes.empty else [])
            cli = st.selectbox("Cliente", nomes)
            serv = st.selectbox("Serviço", lista_servicos + ["Outro"])
            outro = st.text_input("Qual serviço? (se escolheu Outro)")
            valor = st.number_input("Valor (R$)", min_value=0.0, step=5.0, format="%.2f")
            c1, c2 = st.columns(2)
            forma = c1.selectbox("Pagamento", FORMAS)
            dt = c2.date_input("Data", hoje(), format="DD/MM/YYYY")
            if st.form_submit_button("Registrar venda", use_container_width=True):
                servico = outro.strip() if serv == "Outro" else serv
                if valor <= 0 or not servico:
                    st.error("Informe o serviço e um valor maior que zero.")
                else:
                    cid = None
                    if cli != "(avulso)":
                        cid = int(clientes[clientes["nome"] == cli].iloc[0]["id"])
                    gravar("vendas", {"cliente_id": cid, "data": dt.isoformat(),
                                      "cliente": None if cli == "(avulso)" else cli, "valor": valor,
                                      "servico": servico, "profissional": DONA, "comissao": 0.0,
                                      "forma_pagamento": forma})
                    aviso(f"Venda de {brl(valor)} registrada! 💸")

    with t2:
        with st.form("gasto", clear_on_submit=True):
            desc = st.text_input("Descrição (ex.: produtos, aluguel)")
            c1, c2 = st.columns(2)
            val = c1.number_input("Valor (R$)", min_value=0.0, step=5.0, format="%.2f")
            dt = c2.date_input("Data", hoje(), format="DD/MM/YYYY")
            if st.form_submit_button("Registrar gasto", use_container_width=True):
                if not desc.strip() or val <= 0:
                    st.error("Informe a descrição e um valor maior que zero.")
                else:
                    gravar("gastos", {"data": dt.isoformat(), "descricao": desc.strip(), "valor": val})
                    aviso("Gasto registrado.")

    with t3:
        h = hoje()
        c1, c2 = st.columns(2)
        mes = c1.selectbox("Mês", range(1, 13), index=h.month - 1, format_func=lambda m: MESES[m])
        ano = c2.number_input("Ano", 2020, 2100, h.year)
        ini = date(int(ano), mes, 1)
        fim = date(int(ano) + (mes == 12), mes % 12 + 1, 1)

        def do_mes(df):
            if df.empty:
                return df
            return df[(df["data"] >= ini.isoformat()) & (df["data"] < fim.isoformat())].sort_values("data", ascending=False)

        v, g = do_mes(ler("vendas")), do_mes(ler("gastos"))
        total_v = v["valor"].sum() if not v.empty else 0
        total_g = g["valor"].sum() if not g.empty else 0
        c1, c2, c3 = st.columns(3)
        c1.metric("Faturado", brl(total_v))
        c2.metric("Gastos", brl(total_g))
        c3.metric("Lucro", brl(total_v - total_g))

        st.markdown("**Vendas**")
        for _, r in v.iterrows():
            a, b = st.columns([6, 1])
            a.write(f"{dia_br(r['data'])} · {r.get('cliente') or 'Avulso'} · {r['servico']} · **{brl(r['valor'])}**")
            if b.button("🗑️", key=f"v{r['id']}", help="Excluir"):
                apagar("vendas", r["id"]); aviso("Venda excluída.")
        st.markdown("**Gastos**")
        for _, r in g.iterrows():
            a, b = st.columns([6, 1])
            a.write(f"{dia_br(r['data'])} · {r['descricao']} · **{brl(r['valor'])}**")
            if b.button("🗑️", key=f"g{r['id']}", help="Excluir"):
                apagar("gastos", r["id"]); aviso("Gasto excluído.")


# ---------- CLIENTES ----------
else:
    st.title("Clientes")
    with st.expander("➕ Nova cliente"):
        with st.form("cli", clear_on_submit=True):
            nome = st.text_input("Nome")
            tel = st.text_input("WhatsApp (com DDD)")
            niver = st.date_input("Aniversário", value=None, min_value=date(1930, 1, 1), format="DD/MM/YYYY")
            obs = st.text_input("Observação")
            if st.form_submit_button("Salvar", use_container_width=True):
                if not nome.strip():
                    st.error("Informe o nome.")
                else:
                    gravar("clientes", {"nome": nome.strip(), "whatsapp": fone(tel) or None,
                                        "aniversario": niver.isoformat() if niver else None,
                                        "observacao": obs or None})
                    aviso("Cliente cadastrada! 🎉")

    busca = st.text_input("🔎 Buscar", placeholder="Nome ou WhatsApp")
    lista = clientes.copy()
    if busca and not lista.empty:
        lista = lista[lista["nome"].str.contains(busca, case=False, na=False) |
                      lista["whatsapp"].astype(str).str.contains(busca, na=False)]
    if lista.empty:
        st.info("Nenhuma cliente encontrada.")
    for _, r in lista.sort_values("nome").iterrows():
        a, b, c = st.columns([4, 1, 1])
        a.markdown(f"**{r['nome']}**  \n{r.get('whatsapp') or 'sem WhatsApp'}")
        link = zap(r.get("whatsapp"), f"Oi, {r['nome']}! Tudo bem? Aqui é do {APP_NAME}. 💇‍♀️")
        if link:
            b.link_button("💬", link)
        if c.button("🗑️", key=f"c{r['id']}", help="Excluir cliente"):
            st.session_state["apagar_cli"] = (int(r["id"]), r["nome"])
    if "apagar_cli" in st.session_state:
        cid, nome = st.session_state["apagar_cli"]
        st.warning(f"Excluir {nome}? O histórico de vendas continua salvo.")
        s, n = st.columns(2)
        if s.button("Sim, excluir"):
            apagar("clientes", cid)
            del st.session_state["apagar_cli"]
            aviso("Cliente excluída.")
        if n.button("Não"):
            del st.session_state["apagar_cli"]
            st.rerun()
