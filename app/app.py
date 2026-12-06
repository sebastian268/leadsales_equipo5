"""Churn Engine · LeadSales — tablero de Streamlit (Equipo 5 · La Estrella Roja de Querétaro).

Cinco pantallas:
  Inicio · Análisis de incidencias · Vista de cuenta · Alertas y priorización · Modelo

Se corre desde la raíz de la carpeta:   streamlit run app/app.py, al menos en la terminal de visual
Lee los CSV de `data/` y carga el modelo de `models/`. La lógica de datos vive en leadsales_bi.py (la misma del notebook) y los
elementos de la interfaz (menú, indicadores, gráficas, tablas) en componentes.py.
"""
import sys
from pathlib import Path


import pandas as pd
import streamlit as st

RAIZ = Path(__file__).parent.parent
DATOS = RAIZ / "data"
MODELO = RAIZ / "models" / "modelo_churn.joblib"
sys.path.insert(0, str(Path(__file__).parent))
import cargas  # noqa: E402
import leadsales_bi as bi  # noqa: E402
import componentes as ui  # noqa: E402
import modelo as mdl  # noqa: E402

st.set_page_config(page_title="Churn Engine · LeadSales", layout="wide")

MESES_ES = {1: "ene", 2: "feb", 3: "mar", 4: "abr", 5: "may", 6: "jun", 7: "jul", 8: "ago", 9: "sep", 10: "oct", 11: "nov", 12: "dic"}
pct = lambda v, n=1: f"{v * 100:.{n}f}%"
mes_txt = lambda p: f"{MESES_ES[p.month]} {p.year}"


# ---------------------------------------------------------------------------
# Datos (se leen una sola vez)
# ---------------------------------------------------------------------------
@st.cache_data
def cargar_todo():
    d = bi.cargar(DATOS)
    d["tickets"] = bi.cargar_tickets(DATOS, d["perfil"])
    return d


@st.cache_resource
def cargar_modelo():
    return mdl.cargar_artefacto(MODELO)


@st.cache_data
def puntuar_cuentas(corte_mtime):
    """Puntúa con el modelo serializado la tabla de variables al corte. Devuelve (puntajes, aviso)."""
    art, aviso = cargar_modelo()
    if art is None:
        return None, aviso
    archivos = sorted(DATOS.glob("features_corte_*.csv"))
    if not archivos:
        return None, "No hay tabla de variables (features_corte_*.csv) en data/: se usan las probabilidades del archivo de puntajes."
    try:
        f = pd.read_csv(archivos[-1])
        p = mdl.puntuar(art, f)
        s, _ = mdl.aplicar_puntajes(D["scores"], p)
    except Exception as exc:
        return None, f"No se pudo puntuar con el modelo ({exc}): se usan las probabilidades del archivo de puntajes."
    if s["p_baja_30d"].isna().any():
        return None, "La tabla de variables no cubre todas las cuentas del archivo de puntajes: se usan las probabilidades del archivo."
    return s, aviso


try:
    D = cargar_todo()
except FileNotFoundError as e:
    st.error(f"Falta un archivo en la carpeta data/: {e.filename}. Hacen falta: perfil_cuentas.csv, panel_mensual.csv, tickets_tiempos.csv, bi_metricas_modelo.csv, bi_importancia_variables.csv, bi_scores_corte_2026-10-31.csv y bi_sensibilidad_capacidad.csv.")
    st.stop()

T, PERFIL, PANEL, SCORES = D["tickets"], D["perfil"], D["panel"], D["scores"]
ARTEFACTO, AVISO_MODELO = cargar_modelo()
_s, _aviso = puntuar_cuentas(SCORES["p_baja_30d"].sum())
if _s is not None:
    SCORES = _s
    PUNTAJES_EN_VIVO = True
else:
    PUNTAJES_EN_VIVO = False
AVISO_MODELO = _aviso or AVISO_MODELO
HORIZONTE, UNIDAD = (ARTEFACTO or {}).get("horizonte_dias", 30), (ARTEFACTO or {}).get("unidad", "cuenta")

# Textos que dependen de los datos: se calculan aquí para que cambien solos al subir un CSV nuevo
dia_mes = lambda d: f"{d.day}-{MESES_ES[d.month]}"
INI, FIN = T["abierto_utc"].min(), T["abierto_utc"].max()
CORTE = pd.to_datetime(SCORES["corte"].iloc[0])
PERIODO_LARGO = f"{dia_mes(INI)} al {dia_mes(FIN)} de {FIN.year}" if INI.year == FIN.year else f"{dia_mes(INI)} {INI.year} al {dia_mes(FIN)} {FIN.year}"
PERIODO_CORTO = f"{MESES_ES[INI.month]}–{MESES_ES[FIN.month]} {FIN.year}" if INI.year == FIN.year else f"{mes_txt(INI)} – {mes_txt(FIN)}"
CORTE_TXT = dia_mes(CORTE)
_cap = D["sens"][D["sens"]["capacidad"].str.startswith("Top 10%")]
ESCAPAN = f"{(1 - float(_cap['Recall@K'].iloc[0])) * 100:.0f}%" if len(_cap) else "una parte importante"   # bajas que no entran al cupo
_resp = T["primera_respuesta_utc"].notna()
BOT = f"{((T['primera_respuesta_utc'] != T['primera_respuesta_persona_utc']) & _resp).sum() / max(_resp.sum(), 1) * 100:.0f}%"  # primeras respuestas que no son de una persona


# ===========================================================================
# 1 · INICIO
# ===========================================================================
def pantalla_inicio():
    ui.encabezado("Inicio", f"Resumen de la fricción de soporte. Datos reales de Intercom (marcas de tiempo), {PERIODO_LARGO}.")
    ui.fila_kpis([
        ("Tickets de soporte", f"{len(T):,}", "Conversaciones de soporte abiertas en el periodo."),
        ("Cuentas con incidencias", f"{T['account_id'].nunique():,}", f"Cuentas distintas que abrieron al menos un ticket entre {dia_mes(INI)} y {dia_mes(FIN)}: "
         f"{T['account_id'].nunique() / len(PERFIL) * 100:.1f}% de las {len(PERFIL):,} cuentas del universo. "
         "El universo es la base de cuentas de perfil_cuentas.csv (activas y dadas de baja); se cambia subiendo ese archivo en «Actualizar datos»."),
        ("Sin cierre registrado", f"{int(T['sin_cierre'].sum()):,}",
         "Tickets sin fecha de cierre en la foto. El cierre está censurado: no todos están realmente sin resolver."),
    ])

    m = bi.tickets_por_mes(T)
    m["mes"] = m["periodo"].map(mes_txt)
    ui.grafica_linea(m, x="mes", y="tickets", titulo="Evolución mensual de tickets",
                     ayuda="Número de tickets de soporte abiertos cada mes (" + PERIODO_CORTO + "). Sirve para ver si la carga de soporte sube o baja en el tiempo.")
    pico, ultimo = m.loc[m["tickets"].idxmax()], m.iloc[-1]
    if ultimo["tickets"] < 0.8 * pico["tickets"]:
        ui.nota(f"El pico fue en {pico['mes']} ({int(pico['tickets']):,} tickets) y el último mes, {ultimo['mes']}, tuvo {int(ultimo['tickets']):,}. "
                "Antes de leerlo como mejora, conviene confirmar con soporte si cambió el volumen real o la forma de registrar "
                "(el diccionario de datos indica reglas de curaduría distintas desde agosto de 2026).")

    a, b = st.columns(2)
    with a:
        r = bi.tabla_tiempos_respuesta(T)
        r["etiqueta"] = r["tickets"].map(lambda v: f"{v:,}")
        ui.grafica_barras(r, x="tickets", y="tramo", titulo="Tiempo a la primera respuesta humana", texto="etiqueta", orden=r["tramo"].tolist(),
                         colores={"Sin respuesta humana": ui.ALERTA},
                         ayuda="Cuánto tardó una persona del equipo en responder por primera vez, agrupado por tramos de tiempo. La barra naranja son los tickets que nunca recibieron respuesta humana.")
        ui.nota(f"El {BOT} de las primeras respuestas son del bot (Lisa); aquí solo cuenta la primera respuesta de una persona.")
    with b:
        c = bi.cuentas_con_mas_tickets(T, 8).merge(PERFIL[["account_id", "plan"]], on="account_id")
        c = c.rename(columns={"account_id": "Cuenta", "tickets": "Tickets", "sin_cierre": "Sin cierre", "sin_resp_humana": "Sin resp. humana", "plan": "Plan"})
        ui.tabla(c[["Cuenta", "Plan", "Tickets", "Sin cierre", "Sin resp. humana"]], titulo="Cuentas con más tickets", height=330,
                 ayuda="Las 8 cuentas con más tickets en todo el periodo, con su plan y cuántos siguen sin cierre o sin respuesta humana. Son candidatas a seguimiento.")
    ui.nota("**Nota sobre categorías:** el archivo de tickets solo trae tiempos, sin categoría, texto ni sentimiento. "
            "Las pantallas de categorías del diseño se sustituyen por métricas reales de tiempos y estado; "
            "para clasificar por tema (Acceso, Integraciones, Facturación…) haría falta el texto de las conversaciones.", tipo="info")


# ===========================================================================
# 2 · ANÁLISIS DE INCIDENCIAS
# ===========================================================================
def pantalla_incidencias():
    ui.encabezado("Análisis de incidencias", "¿Qué cuentas tienen fricción operativa y necesitan seguimiento?")
    periodos = list(pd.period_range(T["periodo"].min(), T["periodo"].max(), freq="M"))   # meses con datos
    f1, f2, f3 = st.columns(3)
    rango = ui.selector_periodo(periodos, mes_txt, f1, f2)
    planes_op = sorted(PERFIL["plan"].dropna().unique())
    planes = f3.multiselect("Plan", planes_op, default=planes_op)
    if rango is None:   # el mes inicial es posterior al final: el componente ya mostró el error
        return
    ini, fin = rango

    X = T[(T["periodo"] >= ini) & (T["periodo"] <= fin) & (T["plan"].isin(planes))]
    if X.empty:
        ui.nota("No hay tickets con esos filtros.", tipo="warning")
        return
    sin_resp = X["primera_respuesta_persona_utc"].isna()
    ui.fila_kpis([
        ("Incidencias recurrentes", f"{len(bi.cuentas_recurrentes(X, 10)):,}", "Cuentas con 10 o más tickets en el periodo seleccionado."),
        ("Sin respuesta humana", f"{int(sin_resp.sum()):,}", pct(sin_resp.mean()) + " de los tickets: nunca respondió una persona del equipo."),
        ("Sin cierre registrado", f"{int(X['sin_cierre'].sum()):,}", "El cierre está censurado en la foto."),
    ])

    a, b = st.columns(2)
    with a:
        r = bi.tabla_tiempos_respuesta(X)
        ui.tabla(r.assign(pct=r["pct"] * 100).rename(columns={"tramo": "Tramo", "tickets": "Tickets", "pct": "%"}),
                 titulo="Tabla de tickets por tiempo de primera respuesta humana",
                 ayuda="Mismos tramos de tiempo que en Inicio, pero con el periodo y los planes que elegiste en los filtros. «%» es la parte del total de tickets filtrados.",
                 column_config={"%": st.column_config.NumberColumn(format="%.1f%%")})
    with b:
        e = bi.tickets_por_estado(X)
        e["etiqueta"] = e["tickets"].map(lambda v: f"{v:,} ({v / e['tickets'].sum() * 100:.0f}%)")
        ui.grafica_barras(e, x="tickets", y="estado", titulo="Tickets por estado de atención", alto=280, texto="etiqueta",
                         colores={"Sin cierre registrado (con respuesta humana)": ui.GRIS, "Sin cierre ni respuesta humana": ui.ALERTA},
                         ayuda="Azul: Cerrado, tiene fecha de cierre. Gris: sin cierre registrado, aún no hay cierre en la foto de datos aunque una persona haya respondido. Naranja: sin cierre ni respuesta humana, nadie del equipo contestó. El cierre está censurado: sin cierre no siempre significa sin resolver.")

    ui.seccion("Detalle de tickets (los más recientes primero)", "Lista de tickets individuales del periodo y planes filtrados. Respuesta humana está en horas desde que se abrió; Cierre, en días.", nivel=0)
    n_det = ui.campo_cantidad("Tickets a mostrar", len(X), 25, 5, "los tickets de los filtros")
    det = X.sort_values("abierto_utc", ascending=False).head(n_det).copy()
    det["Respuesta humana (h)"] = det["resp_humana_h"].round(1)
    det["Cierre (días)"] = det["cierre_d"].round(1)
    ui.tabla(det[["ticket_id", "account_id", "plan", "abierto_utc", "Respuesta humana (h)", "Cierre (días)", "estado"]].rename(
        columns={"ticket_id": "Ticket", "account_id": "Cuenta", "plan": "Plan", "abierto_utc": "Abierto", "estado": "Estado"}))


# ===========================================================================
# 3 · VISTA DE CUENTA
# ===========================================================================
def pantalla_cuenta():
    ui.encabezado("Vista de cuenta", "Todo lo que sabemos de una cuenta: datos, soporte, actividad y tickets.")
    cuentas = SCORES.sort_values("rank_riesgo")["account_id"].tolist()
    cuenta = st.selectbox("Cuenta (ordenadas por riesgo; la primera es la de mayor riesgo)", cuentas, index=0)
    p = PERFIL[PERFIL["account_id"] == cuenta].iloc[0]
    s = SCORES[SCORES["account_id"] == cuenta].iloc[0]
    tc = T[T["account_id"] == cuenta]

    a, b = st.columns(2)
    with a:
        ui.seccion("Datos de la cuenta", "Perfil de la cuenta elegida: plan, segmento, estado, antigüedad y MRR (ingreso mensual recurrente, en dólares).")
        ui.fila_kpis([("Plan", p["plan"], None), ("Segmento", p["segmento"], None)])
        ui.fila_kpis([("Estado", str(p["estado"]).capitalize(), None), ("Antigüedad", f"{int(p['antiguedad_dias'])} días", None)])
        ui.nota(f"MRR: ${s['mrr_usd']:,.0f} USD/mes · País: {p['pais']} · Industria: {p['industria']}")
    with b:
        ui.seccion("Indicadores de soporte", "Resumen de los tickets de esta cuenta y su probabilidad de baja a 30 días según el modelo. La mediana de respuesta humana es el tiempo típico hasta que una persona contesta.")
        med = tc["resp_humana_h"].median()
        ui.fila_kpis([("Tickets", f"{len(tc)}", None), ("Sin cierre", f"{int(tc['sin_cierre'].sum())}", None),
                      ("Resp. humana (mediana)", "—" if pd.isna(med) else f"{med:.1f} h", None)])
        ui.nota(f"Sin respuesta humana: {int(tc['primera_respuesta_persona_utc'].isna().sum())} tickets. "
                f"Probabilidad de baja a 30 días: {pct(s['p_baja_30d'])} (puesto {int(s['rank_riesgo'])} de {len(SCORES):,}).")

    ui.seccion("Actividad en el CRM", "Uso del producto mes a mes mientras la cuenta estuvo activa. Una caída sostenida de días activos o mensajes suele anticipar una baja.")
    act = bi.actividad_cuenta(PANEL, cuenta)
    act = act[act["estado_en_mes"] == "activa"].copy()
    if act.empty:
        ui.nota("Esta cuenta no tiene meses activos en el panel.", tipo="info")
    else:
        act["mes"] = act["periodo"].map(mes_txt)
        g1, g2 = st.columns(2)
        with g1:
            ui.grafica_barras(act, x="mes", y="dias_activos", titulo="Días activos por mes", alto=280, horizontal=False, rango_y=[0, 33],
                             ayuda="Días del mes en que la cuenta usó el producto (máximo 31).")
        with g2:
            ui.grafica_linea(act, x="mes", y="n_mensajes", titulo="Mensajes por mes", alto=280,
                         ayuda="Mensajes enviados desde la cuenta cada mes. Refleja cuánto usa la plataforma.")

    ui.seccion("Historial de tickets", "Todos los tickets de esta cuenta, del más reciente al más antiguo, con tiempos de respuesta humana (horas) y de cierre (días).")
    if tc.empty:
        ui.nota("Esta cuenta no tiene tickets de soporte.", tipo="info")
    else:
        h = tc.sort_values("abierto_utc", ascending=False).copy()
        h["Respuesta humana (h)"] = h["resp_humana_h"].round(1)
        h["Cierre (días)"] = h["cierre_d"].round(1)
        ui.tabla(h[["ticket_id", "abierto_utc", "Respuesta humana (h)", "Cierre (días)", "estado"]].rename(
            columns={"ticket_id": "Ticket", "abierto_utc": "Abierto", "estado": "Estado"}))


# ===========================================================================
# 4 · ALERTAS Y PRIORIZACIÓN
# ===========================================================================
def pantalla_alertas():
    ui.encabezado("Alertas y priorización", f"Cuentas activas ordenadas por probabilidad de baja a 30 días (modelo Gradient Boosting calibrado, corte {CORTE_TXT}).")
    ui.nota(f"Horizonte: baja en los próximos **{HORIZONTE} días** · Unidad de análisis: **{UNIDAD}** (workspace) · Corte {CORTE_TXT}.", tipo="info")
    if AVISO_MODELO:
        ui.nota(AVISO_MODELO, tipo="warning")
    cupo_def = int((SCORES["top10_cupo"] == 1).sum())
    c1, c2, c3 = st.columns(3)
    with c1:
        K = ui.campo_cantidad("Capacidad K (cuentas a revisar al mes)", len(SCORES), cupo_def, 10, "las cuentas activas")
    with c2:
        umbral = ui.campo_porcentaje("Probabilidad mínima de baja para alertar (%)", 0, 0, 60, 1, clave="umbral",
                                     ayuda="Solo entran al cupo las cuentas con probabilidad igual o mayor a este valor, aunque quede espacio dentro de K. 0 % = solo manda K.")
    with c3:
        st.markdown("<div style='height:1.75rem'></div>", unsafe_allow_html=True)   # alinea la casilla con los campos
        solo_cupo = st.checkbox("Solo cuentas en el cupo", value=True)
    f1, f2 = st.columns([1.2, 1.4])
    planes_op = sorted(SCORES["plan"].dropna().unique())
    planes = f1.multiselect("Plan", planes_op, default=planes_op)
    arq_op = sorted(SCORES["cluster_arquetipo"].unique())
    arqs = f2.multiselect("Arquetipo (modelo)", arq_op, default=arq_op)

    SC = SCORES.copy()
    SC["top10_cupo"] = ((SC["rank_riesgo"] <= K) & (SC["p_baja_30d"] >= umbral)).astype(int)
    SC["tier_riesgo"] = pd.cut(SC["rank_riesgo"], [0, K / 2, K, 2 * K, len(SC) + 1], labels=["1_Top5%", "2_Top5-10%", "3_Top10-20%", "4_Resto"]).astype(str)
    S = SC[SC["plan"].isin(planes) & SC["cluster_arquetipo"].isin(arqs)]
    cupo = S[S["top10_cupo"] == 1]
    base = cupo if solo_cupo else S
    if base.empty:
        ui.nota("No hay cuentas con esos filtros.", tipo="warning")
        return

    esperadas_cupo, esperadas_tot = SC.loc[SC["top10_cupo"] == 1, "p_baja_30d"].sum(), SC["p_baja_30d"].sum()
    ui.fila_kpis([
        ("Cuentas con alerta", f"{len(cupo):,}", f"Cuentas dentro del cupo: las K = {K:,} de mayor riesgo con probabilidad ≥ {pct(umbral, 0)}."),
        ("Alta prioridad", f"{int((S['tier_riesgo'] == '1_Top5%').sum()):,}", "La mitad superior del cupo (K/2 cuentas de mayor riesgo)."),
        ("MRR expuesto (USD/mes)", f"${cupo['mrr_usd'].sum():,.0f}", "MRR expuesto ≠ MRR salvable."),
        ("Bajas esperadas en el cupo", f"{esperadas_cupo:,.0f} de {esperadas_tot:,.0f}", f"Suma de probabilidades calibradas: {pct(esperadas_cupo / esperadas_tot, 0)} del riesgo total cae en el cupo. Es una estimación, no un conteo."),
    ])

    t = base.sort_values("rank_riesgo").copy()
    t["prioridad"] = t["tier_riesgo"].map({"1_Top5%": "Alta", "2_Top5-10%": "Media", "3_Top10-20%": "Baja"}).fillna("Sin prioridad")
    t["regla"] = t["regla_ho6_candidata"].str.split(" · ").str[0]
    t["señales"] = t["n_senales"]
    ui.seccion("Tabla de cuentas priorizadas", f"Cuentas activas ordenadas por probabilidad de baja a 30 días (modelo Gradient Boosting, corte {CORTE_TXT}). Prioridad Alta = Top-5% de mayor riesgo; Media = Top 5–10%. Señales = alertas de uso, mora, soporte o canales que coinciden en la cuenta.", nivel=0)
    if t.empty:
        ui.nota("No hay cuentas con esos filtros.", tipo="warning")
        return
    n = ui.campo_cantidad("Cuentas a mostrar", len(t), 50, 10, "las cuentas de los filtros")
    vista = t.head(n).assign(p=lambda d: d["p_baja_30d"] * 100)[
        ["rank_riesgo", "account_id", "plan", "p", "mrr_usd", "señales", "prioridad", "cluster_arquetipo"]]
    ui.tabla(vista, column_config={
        "rank_riesgo": st.column_config.NumberColumn("#"), "account_id": "Cuenta", "plan": "Plan",
        "p": st.column_config.ProgressColumn("P(baja 30d)", min_value=0, max_value=100, format="%.1f%%"),
        "mrr_usd": st.column_config.NumberColumn("MRR (USD)", format="$%.0f"), "señales": "Señales",
        "prioridad": "Prioridad", "cluster_arquetipo": "Arquetipo"})
    st.download_button("Descargar tabla (CSV)", data=t.drop(columns=["señales"]).to_csv(index=False).encode("utf-8"),
                       file_name="cuentas_priorizadas.csv", mime="text/csv")

    ui.seccion("Detalle de una cuenta", "Elige una cuenta de la tabla para ver por qué está en la lista y qué acción se sugiere. Las reglas son hipótesis candidatas, no política desplegada.")
    sel = st.selectbox("Cuenta", t["account_id"].tolist())
    r = t[t["account_id"] == sel].iloc[0]
    a, b = st.columns(2)
    with a:
        ui.tarjeta_texto("Razón de la alerta", bi.razon_alerta(r),
                         f"Probabilidad de baja: {pct(r['p_baja_30d'])} · Arquetipo: {r['cluster_arquetipo']} · MRR ${r['mrr_usd']:,.0f}",
                         ayuda="Las señales de la cuenta que coinciden con su riesgo (caída de uso, mora, inactividad, soporte sin respuesta humana, canales desconectados).")
    with b:
        ui.tarjeta_texto("Acción sugerida", bi.ACCION_POR_REGLA.get(r["regla"], "Revisión humana."),
                         f"Regla candidata {r['regla']}: hipótesis, no política desplegada. Estado: {r['estado_arbitraje_sugerido']}.",
                         ayuda="Siguiente paso sugerido para el equipo KAM según la regla candidata de la cuenta. Es una recomendación para revisión humana.")

    with st.expander("Cómo leer esta pantalla y sus límites"):
        st.markdown(
            "- Es una **cola de revisión**: ordena por probabilidad de baja; no mide si actuar retiene a la cuenta (eso lo mide el piloto A/B).\n"
            f"- Se escapa ~{ESCAPAN} de las bajas: cuentas que usan el producto hasta el final. Un score bajo no significa cuenta segura.\n"
            "- Las reglas de acción son **candidatas**, no política desplegada. MRR expuesto ≠ MRR salvable.\n"
            f"- El tablero carga el modelo ya entrenado (models/modelo_churn.joblib) y lo aplica a la tabla de variables al corte {CORTE_TXT}; no reentrena.")




def pantalla_modelo():
    ui.encabezado("Modelo", f"Resultados del modelo que genera las alertas: probabilidad calibrada de baja en {HORIZONTE} días por {UNIDAD}.")
    ui.nota(f"Horizonte: **{HORIZONTE} días** · Unidad: **{UNIDAD}** · Modelo en uso: **{(ARTEFACTO or {}).get('campeon', 'Gradient Boosting')}** (corte {CORTE_TXT}) · "
            + ("probabilidades calculadas por el modelo cargado." if PUNTAJES_EN_VIVO else "probabilidades leídas del archivo de puntajes."), tipo="info")
    if AVISO_MODELO:
        ui.nota(AVISO_MODELO, tipo="warning")
    M = D["metricas"]
    campeon = M[~M["modelo"].str.contains("baseline", case=False)]
    nombre_c = campeon["modelo"].iloc[0] if len(campeon) else None
    def val(modelo, met):
        r = M[(M["modelo"] == modelo) & (M["metrica"] == met)]
        return None if r.empty else r.iloc[0]
    kp = []
    for met, ayuda in [("PR-AUC", "Área bajo la curva precisión–exhaustividad: qué tan bien concentra las bajas arriba de la lista (la base es la tasa de baja)."),
                       ("ROC-AUC", "Probabilidad de que una cuenta que se da de baja tenga mayor riesgo que una que no."),
                       ("Brier", "Error cuadrático de las probabilidades: más bajo es mejor calibrado.")]:
        r = val(nombre_c, met)
        if r is not None:
            kp.append((met, f"{r['valor']:.3f}", f"IC 95 %: {r['ic95_inf']:.3f} – {r['ic95_sup']:.3f}. {ayuda} Muestra: {r['muestra']}."))
    sens = D["sens"]
    k10 = sens[sens["capacidad"].str.startswith("Top 10%")]
    if len(k10):
        kp.append(("Recall@Top-10%", pct(float(k10["Recall@K"].iloc[0])), f"De las bajas reales, la parte que cae dentro del cupo Top-10%. Quedan fuera ~{ESCAPAN}."))
    if kp:
        ui.fila_kpis(kp)
    ui.seccion("Métricas: modelo vs. referencia", "Evaluación temporal: el modelo se entrena con meses anteriores y se prueba en agosto–septiembre 2026. IC 95 % por remuestreo.")
    pv = M.assign(texto=M.apply(lambda r: f"{r['valor']:.3f} [{r['ic95_inf']:.3f}, {r['ic95_sup']:.3f}]", axis=1)).pivot_table(index="metrica", columns="modelo", values="texto", aggfunc="first").reset_index().rename(columns={"metrica": "Métrica"})
    ui.tabla(pv)
    a, b = st.columns(2)
    with a:
        imp = D["import"].sort_values("importancia_pr_auc", ascending=False).head(12)
        ui.grafica_barras(imp.assign(v=imp["importancia_pr_auc"].round(4)), "v", "variable_legible", "Variables que más aportan (caída de PR-AUC al permutar)",
                          orden=list(imp["variable_legible"]), alto=420,
                          ayuda="Importancia por permutación: cuánto empeora el PR-AUC al desordenar esa variable. Mide qué usa el modelo, no causalidad.")
    with b:
        ui.grafica_barras(sens.assign(v=(sens["Recall@K"] * 100).round(1)), "v", "capacidad", "Bajas capturadas según la capacidad de revisión (% de las bajas)",
                          orden=list(sens["capacidad"]), alto=420,
                          ayuda="Recall@K: parte de las bajas reales que entra en el cupo de revisión al revisar el Top-K%.")
    ui.tabla(sens.rename(columns={"revisiones": "Revisiones", "bajas capturadas": "Bajas capturadas", "Precision@K": "Precisión@K", "Recall@K": "Recall@K", "Lift@K": "Lift@K",
                                  "MRR de bajas capturadas (USD/mes)": "MRR capturado (USD/mes)", "% del MRR total de bajas": "% del MRR de bajas"}),
             titulo="Sensibilidad a la capacidad (Top-K)", ayuda="Qué pasa con las bajas capturadas y el MRR si el equipo puede revisar más o menos cuentas.")
    ui.seccion("Explicación de una cuenta", "Las señales de una cuenta que coinciden con su riesgo; para el detalle completo ve a «Alertas y priorización».")
    top = SCORES.sort_values("rank_riesgo").head(200)["account_id"].tolist()
    cta = st.selectbox("Cuenta (las 200 de mayor riesgo)", top, key="modelo_cuenta")
    r = SCORES[SCORES["account_id"] == cta].iloc[0]
    ui.tarjeta_texto("Por qué está en la lista", bi.razon_alerta(r), f"Probabilidad de baja a {HORIZONTE} días: {pct(r['p_baja_30d'])} · Arquetipo: {r['cluster_arquetipo']}")
    with st.expander("Por qué este enfoque y sus límites", expanded=True):
        st.markdown(
            f"- **Gradient Boosting (poco profundo) + calibración de Platt**: captura relaciones no lineales con pocas variables y las probabilidades quedan interpretables como riesgo ({HORIZONTE} días).\n"
            "- **Comparado con una regresión logística** de referencia con validación temporal (sin mezclar meses futuros con pasados) para no filtrar información del futuro.\n"
            "- **Top-K por capacidad**: el equipo solo puede revisar K cuentas al mes; por eso se ordena y se corta por capacidad, no por un umbral único.\n"
            f"- **Límites**: el modelo ordena riesgo, no mide si actuar retiene a la cuenta (eso lo medirá un piloto A/B); ~{ESCAPAN} de las bajas no entran al cupo; el cierre de tickets está censurado; "
            "la importancia de variables describe qué usa el modelo, no causas; las reglas de acción son hipótesis.")


COMO_USAR = f"""
### Qué es este tablero
Muestra, sobre datos reales de LeadSales ({PERIODO_CORTO}, corte {CORTE_TXT}), la fricción de soporte y una **cola de revisión** de cuentas con riesgo de baja. No ejecuta el modelo: lee puntajes ya calculados.

### Las 4 pantallas
- **Inicio:** resumen de tickets, cuentas con incidencias y tickets sin cierre registrado.
- **Análisis de incidencias:** tickets por mes, tiempos de respuesta, estado y cuentas con más tickets. Filtros de periodo y plan arriba.
- **Vista de cuenta:** una cuenta a la vez: datos, soporte, actividad e historial de tickets.
- **Alertas y priorización:** las cuentas del cupo de revisión ordenadas por riesgo, con la razón de la alerta y la acción sugerida. Se puede descargar en CSV.

### De dónde salen los datos
| Datos | Quién los genera | Archivo en `data/` |
|---|---|---|
| Tickets | Exportación de Intercom (marcas de tiempo) | `tickets_tiempos.csv` |
| Puntajes y sensibilidad a la capacidad | **El modelo** (notebook de modelado) | `bi_scores_…`, `bi_sensibilidad_capacidad` |
| Cuentas (universo) y panel mensual | Paquete de datos del proyecto | `perfil_cuentas`, `panel_mensual` |

**El tablero no reentrena el modelo.** Carga el modelo ya entrenado (`models/modelo_churn.joblib`) y lo aplica a la tabla de variables al corte (`data/features_corte_*.csv`) para calcular las probabilidades; el archivo de puntajes aporta los datos de cada cuenta (plan, arquetipo, señales, MRR). En «Alertas y priorización» puedes cambiar la capacidad K y la probabilidad mínima.

### Cómo actualizar con datos nuevos
1. Actualiza los datos de entrada y **corre el notebook de modelado completo**. Al final exporta los `bi_*.csv`.
2. En el panel **«Actualizar datos»** (barra lateral, debajo del menú) elige el archivo, descarga la plantilla si la necesitas y sube tu CSV.
3. El tablero revisa que tenga las mismas columnas y tipos que la plantilla. Si hay un error, no se guarda nada y se explica qué corregir.
4. Si pasa, pulsa **«Guardar y usar estos datos»**. El archivo queda como el predeterminado y el anterior se respalda.
5. Si algo sale mal, **«Volver al anterior»** deshace el último cambio.

Los tickets se pueden subir solos. Los puntajes y la sensibilidad a la capacidad conviene subirlos **juntos y de la misma corrida** del modelo, para que sean coherentes.

### Qué no se actualiza solo
- Las fechas, el periodo, el corte y los porcentajes de los textos se calculan de los datos y se actualizan solos. Las notas de interpretación (por ejemplo, por qué baja el volumen de tickets) se escriben a mano: revísalas si los datos cambian mucho.
- Las cuentas deben existir en el perfil de cuentas (el «universo»). Si llegan cuentas nuevas, sube primero el perfil, luego el panel mensual, y al final los datos del modelo y los tickets.
- Si el tablero está en un servidor como Streamlit Cloud, los archivos guardados se pierden al reiniciarlo.

### Cómo leer los resultados
- La alerta es una **cola de revisión**, no una orden: ordena por probabilidad de baja y no mide si actuar retiene a la cuenta (eso lo mediría un piloto A/B).
- Un score bajo no significa cuenta segura: alrededor de {ESCAPAN} de las bajas no entran al cupo.
- «Sin cierre registrado» no es «sin resolver»: la foto de tickets se tomó pocas horas después de abrirlos.
- Las reglas de acción (R-01, R-02…) son hipótesis candidatas, no política desplegada.
"""

# ===========================================================================
# Menú y enrutador
# ===========================================================================
PANTALLAS = {
    "Inicio": pantalla_inicio,
    "Análisis de incidencias": pantalla_incidencias,
    "Vista de cuenta": pantalla_cuenta,
    "Alertas y priorización": pantalla_alertas,
    "Modelo": pantalla_modelo,
}
ui.inyectar_estilos()
activa = ui.menu_lateral(list(PANTALLAS), pie=f"Churn Engine · LeadSales\nDatos {PERIODO_CORTO} · corte {CORTE_TXT}",
                      logo=Path(__file__).parent / "assets" / "logo_leadsales.png")
ui.aviso_datos(DATOS, cargas)
with st.sidebar:
    st.divider()
    ui.panel_carga(DATOS, set(PERFIL["account_id"]), cargas)
    ui.boton_ayuda("Cómo usar este tablero", "Cómo usar el tablero", COMO_USAR)
PANTALLAS[activa]()
