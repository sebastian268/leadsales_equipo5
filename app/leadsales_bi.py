"""leadsales_bi.py · Preparación de datos del tablero Churn Engine · LeadSales.

Este módulo contiene SOLO lógica de datos (sin gráficas), para que el notebook y la
app de Streamlit calculen exactamente las mismas cifras.

Entradas (todas en una misma carpeta, p. ej. `data/`):
  - Paquete de datos de LeadSales: perfil_cuentas.csv, panel_mensual.csv, tickets_tiempos.csv
  - Resultados del modelo: bi_scores_corte_2026-10-31.csv, bi_metricas_modelo.csv,
    bi_sensibilidad_capacidad.csv, bi_importancia_variables.csv
"""
from pathlib import Path

import pandas as pd

NOMBRE_VARIABLE = {                                        # nombres técnicos del modelo -> lenguaje de negocio
    "ch_whatsapp_web_on": "WhatsApp Web conectado",
    "mora_t": "En mora al corte",
    "age_days": "Antigüedad (días)",
    "n_workspaces_cliente": "Nº de workspaces del cliente",
    "delta_pp": "Cambio de días activos (pp)",
    "trend_msgs_3m": "Tendencia de mensajes (3 meses)",
    "share_act_prom3m": "Días activos (promedio 3 meses)",
    "share_act": "Días activos del mes",
    "n_eventos_mora_t": "Eventos de mora del mes",
    "mora_meses_3m": "Meses en mora (de los últimos 3)",
    "trend_msgs_1m": "Tendencia de mensajes (1 mes)",
    "log_tickets_t": "Tickets de soporte del mes",
    "fa_n_facturas_60d": "Facturas en 60 días",
    "log_mrr": "MRR de la cuenta",
    "tickets_3m": "Tickets de soporte (3 meses)",
}


# ---------------------------------------------------------------------------
# Carga
# ---------------------------------------------------------------------------
def cargar(carpeta):
    """Lee los CSV que usa el tablero y devuelve un diccionario de DataFrames ya tipados."""
    carpeta = Path(carpeta)
    d = {
        "perfil": pd.read_csv(carpeta / "perfil_cuentas.csv", parse_dates=["fecha_inicio", "fecha_baja"]),
        "panel": pd.read_csv(carpeta / "panel_mensual.csv"),
        "scores": pd.read_csv(sorted(carpeta.glob("bi_scores_corte_*.csv"))[-1]),
        "metricas": pd.read_csv(carpeta / "bi_metricas_modelo.csv"),
        "sens": pd.read_csv(carpeta / "bi_sensibilidad_capacidad.csv"),
        "import": pd.read_csv(carpeta / "bi_importancia_variables.csv"),
    }
    # Mes como periodo y proporción de días activos (normaliza por los días del mes)
    p = d["panel"]
    p["periodo"] = pd.PeriodIndex(p["mes"], freq="M")
    p["share_act"] = p["dias_activos"] / p["periodo"].dt.days_in_month
    d["import"]["variable_legible"] = d["import"]["variable"].map(NOMBRE_VARIABLE).fillna(d["import"]["variable"])
    return d


# ---------------------------------------------------------------------------
# Tickets de soporte (tickets_tiempos.csv: solo marcas de tiempo, sin texto ni categoría)
# ---------------------------------------------------------------------------
def cargar_tickets(carpeta, perfil=None):
    """Lee tickets_tiempos.csv y calcula tiempos y estado de cada ticket.

    Columnas nuevas: periodo (mes de apertura), resp_humana_h (horas a la primera respuesta
    de una persona), cierre_d (días hasta el cierre) y estado. El cierre está CENSURADO por
    la derecha (la foto se tomó ~14 h después de abrir la conversación): 'sin cierre' no
    significa necesariamente 'sin resolver'. Por eso el estado se llama 'sin cierre registrado'.
    """
    t = pd.read_csv(Path(carpeta) / "tickets_tiempos.csv")
    for c in ["abierto_utc", "primera_respuesta_utc", "primera_respuesta_persona_utc", "cierre_utc"]:
        t[c] = pd.to_datetime(t[c], utc=True).dt.tz_localize(None)
    t["periodo"] = t["abierto_utc"].dt.to_period("M")
    t["resp_humana_h"] = (t["primera_respuesta_persona_utc"] - t["abierto_utc"]).dt.total_seconds() / 3600
    t["cierre_d"] = (t["cierre_utc"] - t["abierto_utc"]).dt.total_seconds() / 86400
    t["estado"] = "Cerrado"
    t.loc[t["cierre_utc"].isna() & t["primera_respuesta_persona_utc"].notna(), "estado"] = "Sin cierre registrado (con respuesta humana)"
    t.loc[t["cierre_utc"].isna() & t["primera_respuesta_persona_utc"].isna(), "estado"] = "Sin cierre ni respuesta humana"
    t["sin_cierre"] = t["cierre_utc"].isna()
    if perfil is not None:
        t = t.merge(perfil[["account_id", "plan", "segmento", "estado"]].rename(columns={"estado": "estado_cuenta"}), on="account_id", how="left")
    return t


def tickets_por_mes(t):
    """Tickets abiertos por mes."""
    return t.groupby("periodo").size().rename("tickets").reset_index()


def tickets_por_estado(t):
    """Conteo y porcentaje de tickets por estado de atención."""
    r = t["estado"].value_counts().rename_axis("estado").reset_index(name="tickets")
    r["pct"] = r["tickets"] / r["tickets"].sum()
    return r


def cuentas_con_mas_tickets(t, top=10):
    """Cuentas con más tickets en el conjunto recibido."""
    g = t.groupby("account_id").agg(tickets=("ticket_id", "size"), sin_cierre=("sin_cierre", "sum"),
                                    sin_resp_humana=("primera_respuesta_persona_utc", lambda s: int(s.isna().sum()))).reset_index()
    return g.sort_values(["tickets", "account_id"], ascending=[False, True]).head(top)


def cuentas_recurrentes(t, minimo=3):
    """Cuentas con al menos `minimo` tickets en el conjunto recibido (fricción recurrente)."""
    n = t.groupby("account_id").size()
    return n[n >= minimo]


def tabla_tiempos_respuesta(t):
    """Distribución de la primera respuesta humana por tramo (en horas)."""
    h = t["resp_humana_h"]
    tramos = pd.cut(h, [-1e-9, 1, 4, 24, 72, 1e9], labels=["≤ 1 h", "1–4 h", "4–24 h", "1–3 días", "> 3 días"])
    r = tramos.value_counts(sort=False).rename_axis("tramo").reset_index(name="tickets")
    sin = int(h.isna().sum())
    r = pd.concat([r, pd.DataFrame([{"tramo": "Sin respuesta humana", "tickets": sin}])], ignore_index=True)
    r["pct"] = r["tickets"] / r["tickets"].sum()
    return r


def actividad_cuenta(panel, cuenta):
    """Días activos y mensajes por mes de una cuenta (panel mensual)."""
    p = panel[panel["account_id"] == cuenta].sort_values("periodo")
    return p[["periodo", "dias_activos", "n_mensajes", "n_tickets_soporte", "mrr_usd", "estado_en_mes"]]


ACCION_POR_REGLA = {
    "R-01": "Verificar el problema de soporte antes de contactar.",
    "R-02": "Revisión humana: contactar para entender la caída o ausencia de uso.",
    "R-03": "Revisión comercial y de cobranza: caída de uso con mora.",
    "R-07": "Revisión humana sin señal clara: monitorear y decidir.",
    "R-08": "No intervenir adicional.",
}


def razon_alerta(fila):
    """Texto con las señales activas de una cuenta del cupo (fila de bi_scores)."""
    r = []
    if fila.get("sig_caida_uso"): r.append("caída de uso")
    if fila.get("sig_inactivo_mes"): r.append("sin actividad en el mes")
    if fila.get("sig_mora"): r.append("en mora")
    if fila.get("sig_soporte_sin_resp_humana"): r.append("soporte sin respuesta humana")
    if fila.get("sig_canales_desconectados"): r.append("canales desconectados")
    return ", ".join(r) if r else "sin señal operativa clara (riesgo alto del modelo)"
