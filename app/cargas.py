"""Carga de archivos nuevos al tablero: validación de plantilla, respaldo y restauración.

No depende de Streamlit (se puede probar y usar desde el notebook). Cinco archivos se pueden actualizar (los que alimentan alguna pantalla):
  · tickets       -> data/tickets_tiempos.csv   (datos crudos de Intercom)
  · puntajes      -> data/bi_scores_corte_2026-10-31.csv
  · sensibilidad  -> data/bi_sensibilidad_capacidad.csv
  · perfil, panel -> data/perfil_cuentas.csv, panel_mensual.csv (base de cuentas)
  Los bi_* son SALIDA DEL MODELO (notebook de modelado). La app no reentrena: carga models/modelo_churn.joblib.

Flujo: validar(...) -> guardar(...) -> (si se arrepienten) restaurar(...).
Al guardar, el archivo que estaba se copia a data/respaldo/ con fecha y hora; restaurar() devuelve el
último respaldo (y se puede repetir para ir más atrás). Los demás CSV de data/ nunca se tocan.
"""
import io
import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd

ARCHIVOS = {
    "tickets": {
        "etiqueta": "Tickets de soporte",
        "archivo": "tickets_tiempos.csv",
        "columnas": ["ticket_id", "account_id", "abierto_utc", "primera_respuesta_utc",
                     "primera_respuesta_persona_utc", "cierre_utc"],
        "fechas": ["abierto_utc", "primera_respuesta_utc", "primera_respuesta_persona_utc", "cierre_utc"],
        "obligatorias": ["ticket_id", "account_id", "abierto_utc"],
        "nota": "Son datos crudos de Intercom (marcas de tiempo). El tablero calcula tiempos y estados a partir de ellos.",
        "ejemplo": ["TK-00001", "WS-00001", "2026-11-01T10:00:00Z", "2026-11-01T10:00:05Z",
                    "2026-11-01T10:20:00Z", "2026-11-01T12:00:00Z"],
    },
    "puntajes": {
        "etiqueta": "Puntajes del modelo",
        "archivo": "bi_scores_corte_2026-10-31.csv",
        "columnas": ["account_id", "corte", "p_baja_30d", "rank_riesgo", "percentil_riesgo", "tier_riesgo",
                     "top10_cupo", "mrr_usd", "p_x_mrr", "plan", "segmento", "age_days", "cluster_arquetipo",
                     "sig_caida_uso", "sig_mora", "sig_inactivo_mes", "sig_soporte_sin_resp_humana",
                     "sig_canales_desconectados", "n_senales", "kam_sesion_30d", "regla_ho6_candidata",
                     "estado_arbitraje_sugerido", "model_version", "rule_version"],
        "numericas": ["p_baja_30d", "rank_riesgo", "percentil_riesgo", "top10_cupo", "mrr_usd", "p_x_mrr",
                      "age_days", "sig_caida_uso", "sig_mora", "sig_inactivo_mes", "sig_soporte_sin_resp_humana",
                      "sig_canales_desconectados", "n_senales", "kam_sesion_30d"],
        "obligatorias": ["account_id", "p_baja_30d", "rank_riesgo", "top10_cupo", "mrr_usd", "plan"],
        "nota": "Este archivo sale del notebook de modelado. Aporta plan, arquetipo, señales y MRR de cada cuenta; las probabilidades se recalculan con el modelo guardado si existe la tabla de variables.",
        "ejemplo": ["WS-00001", "2026-11-30", 0.25, 1, 1.0, "1_Top5%", 1, 100.0, 25.0, "Professional", "WAPI", 120,
                    "Desenganchados", 0, 1, 0, 0, 0, 1, 0, "R-07 · riesgo alto sin señal accionable (REVIEW_REQUIRED)",
                    "ELIGIBLE", "modelo-vX", "reglas-vX"],
    },
    "sensibilidad": {
        "etiqueta": "Sensibilidad a la capacidad",
        "archivo": "bi_sensibilidad_capacidad.csv",
        "columnas": ["capacidad", "revisiones", "bajas capturadas", "Precision@K", "Recall@K", "Lift@K",
                     "MRR de bajas capturadas (USD/mes)", "% del MRR total de bajas"],
        "numericas": ["revisiones", "bajas capturadas", "Precision@K", "Recall@K", "Lift@K",
                      "MRR de bajas capturadas (USD/mes)", "% del MRR total de bajas"],
        "obligatorias": ["capacidad", "revisiones", "Recall@K", "Lift@K"],
        "nota": "Salida del modelo: qué parte de las bajas se captura según cuántas cuentas se revisan (Top 5%, 10%…). Hoy solo alimenta el porcentaje de bajas que se escapan.",
        "ejemplo": ["Top 10% por corte", 457, 104, 0.23, 0.36, 3.57, 16806.62, 0.37],
    },
    "perfil": {
        "etiqueta": "Perfil de cuentas (universo)",
        "archivo": "perfil_cuentas.csv",
        "columnas": ["account_id", "pais", "industria", "segmento", "plan", "estado", "fecha_inicio", "fecha_baja",
                     "precision_fecha_baja", "antiguedad_dias", "mrr_usd", "usuarios_permitidos", "usuarios_registrados",
                     "n_owners", "n_admins", "n_vendedores", "n_usuarios_activos", "whatsapp_web_conectado",
                     "wapi_conectado", "instagram_conectado", "facebook_conectado", "leadbot_activo", "es_coex",
                     "moneda_plan", "mrr_perdido_usd", "n_workspaces_del_cliente", "volvio_antes_del_corte",
                     "fecha_reactivacion"],
        "numericas": ["antiguedad_dias", "mrr_usd"],
        "obligatorias": ["account_id", "plan", "estado", "fecha_inicio"],
        "nota": "Es la base de cuentas: define el «universo» del tablero. Si la cambias, sube también el panel mensual y los puntajes del modelo del mismo corte para que todo sea coherente.",
        "ejemplo": ["WS-00001", "MX", "Hotelería, Turismo y Restaurantes", "B&L", "Basic", "activa", "2026-03-02", "", "",
                    243, 97.0, 3, 3, 1, 2, 0, 3, True, False, True, True, True, False, "USD", "", 1, "", ""],
    },
    "panel": {
        "etiqueta": "Panel mensual de uso",
        "archivo": "panel_mensual.csv",
        "columnas": ["account_id", "mes", "estado_en_mes", "meses_desde_inicio", "plan", "segmento", "industria", "pais",
                     "mrr_usd", "en_morosidad", "n_chats", "n_leads", "n_mensajes", "n_entrantes", "n_salientes",
                     "dias_activos", "n_tickets_soporte", "n_reuniones", "n_eventos_morosidad", "n_recuperaciones_pago"],
        "numericas": ["meses_desde_inicio", "mrr_usd", "n_chats", "n_leads", "n_mensajes", "n_entrantes", "n_salientes",
                      "dias_activos", "n_tickets_soporte", "n_reuniones", "n_eventos_morosidad", "n_recuperaciones_pago"],
        "obligatorias": ["account_id", "mes", "estado_en_mes", "dias_activos", "n_mensajes"],
        "nota": "Una fila por cuenta y mes (mes con formato AAAA-MM). Alimenta la actividad en el CRM de la Vista de cuenta.",
        "ejemplo": ["WS-00001", "2026-03", "activa", 0, "Basic", "B&L", "Hotelería, Turismo y Restaurantes", "MX", 97.0,
                    False, 126, 107, 1546, 695, 851, 28, 0, 3, 1, 1],
    },
}


def ruta(carpeta, clave):
    return Path(carpeta) / ARCHIVOS[clave]["archivo"]


def _carpeta_respaldo(carpeta):
    return Path(carpeta) / "respaldo"


def plantilla(clave):
    """CSV de ejemplo (encabezado correcto + una fila de muestra), en bytes, para descargar."""
    e = ARCHIVOS[clave]
    return pd.DataFrame([e["ejemplo"]], columns=e["columnas"]).to_csv(index=False).encode("utf-8")


def leer(contenido):
    """Lee los bytes de un CSV subido. Devuelve (DataFrame|None, error|None)."""
    try:
        df = pd.read_csv(io.BytesIO(contenido))
    except Exception as exc:  # archivo vacío, no es CSV, codificación rara…
        return None, f"No se pudo leer el archivo como CSV ({type(exc).__name__}). Revisa que sea un .csv separado por comas."
    return df, None


def validar(clave, df, cuentas_validas):
    """Revisa que `df` cumpla la plantilla. Devuelve (errores, avisos, resumen).

    Si `errores` no está vacío, el archivo NO debe guardarse. `cuentas_validas` es el conjunto de
    account_id del perfil (perfil_cuentas.csv), para comprobar que el archivo es coherente con el resto.
    """
    e = ARCHIVOS[clave]
    errores, avisos, resumen = [], [], {}

    faltan = [c for c in e["columnas"] if c not in df.columns]
    if faltan:
        errores.append("Faltan columnas: " + ", ".join(faltan) + ".")
        return errores, avisos, resumen
    sobran = [c for c in df.columns if c not in e["columnas"]]
    if sobran:
        avisos.append("Columnas que el tablero no usa (se conservan): " + ", ".join(sobran) + ".")
    if df.empty:
        errores.append("El archivo no tiene filas.")
        return errores, avisos, resumen

    for c in e["obligatorias"]:
        n = int(df[c].isna().sum())
        if n:
            errores.append(f"La columna {c} tiene {n:,} valores vacíos y es obligatoria.")

    if "account_id" in df.columns and clave != "perfil":
        desconocidas = ~df["account_id"].isin(cuentas_validas)
        if desconocidas.all():
            errores.append("Ninguna account_id existe en perfil_cuentas.csv: ¿es el archivo correcto?")
        elif desconocidas.any():
            avisos.append(f"{int(desconocidas.sum()):,} filas son de cuentas que no están en perfil_cuentas.csv "
                          "(aparecerán sin plan ni segmento).")

    if clave == "tickets":
        if df["ticket_id"].duplicated().any():
            errores.append(f"Hay {int(df['ticket_id'].duplicated().sum()):,} ticket_id repetidos.")
        fechas = {}
        for c in e["fechas"]:
            fechas[c] = pd.to_datetime(df[c], utc=True, errors="coerce")
            malas = int((fechas[c].isna() & df[c].notna()).sum())
            if malas:
                errores.append(f"La columna {c} tiene {malas:,} fechas con formato inválido (se espera p. ej. 2026-11-01T10:00:00Z).")
        if not errores:
            if (fechas["cierre_utc"] < fechas["abierto_utc"]).any():
                errores.append("Hay tickets con cierre anterior a la apertura.")
            if (fechas["primera_respuesta_utc"] < fechas["abierto_utc"]).any():
                errores.append("Hay tickets con primera respuesta anterior a la apertura.")
        if not errores:
            resumen = {"Filas": f"{len(df):,}", "Cuentas": f"{df['account_id'].nunique():,}",
                       "Periodo": f"{fechas['abierto_utc'].min():%Y-%m-%d} a {fechas['abierto_utc'].max():%Y-%m-%d}"}
    else:
        for c in e["numericas"]:
            if pd.to_numeric(df[c], errors="coerce").isna().sum() > df[c].isna().sum():
                errores.append(f"La columna {c} debe ser numérica.")
        if clave == "perfil":
            if df["account_id"].duplicated().any():
                errores.append("Hay account_id repetidas: debe haber una fila por cuenta.")
            if not df["estado"].isin(["activa", "baja"]).all():
                errores.append("La columna estado solo puede tener los valores «activa» o «baja».")
            if pd.to_datetime(df["fecha_inicio"], errors="coerce").isna().any():
                errores.append("La columna fecha_inicio tiene fechas con formato inválido (se espera AAAA-MM-DD).")
            if not errores:
                resumen = {"Cuentas": f"{len(df):,}", "Activas": f"{int((df['estado'] == 'activa').sum()):,}"}
        elif clave == "panel":
            if not df["mes"].astype(str).str.match(r"^\d{4}-\d{2}$").all():
                errores.append("La columna mes debe tener formato AAAA-MM (p. ej. 2026-10).")
            if not errores:
                resumen = {"Filas": f"{len(df):,}", "Cuentas": f"{df['account_id'].nunique():,}",
                           "Meses": f"{df['mes'].min()} a {df['mes'].max()}"}
        elif clave == "puntajes":
            if df["account_id"].duplicated().any():
                errores.append("Hay account_id repetidas: debe haber una fila por cuenta.")
            if not errores:
                if not pd.to_numeric(df["p_baja_30d"]).between(0, 1).all():
                    errores.append("p_baja_30d debe estar entre 0 y 1.")
                if not set(pd.to_numeric(df["top10_cupo"]).unique()) <= {0, 1}:
                    errores.append("top10_cupo solo puede ser 0 o 1.")
                if df["rank_riesgo"].duplicated().any():
                    errores.append("rank_riesgo tiene valores repetidos.")
            if not errores:
                resumen = {"Cuentas": f"{len(df):,}", "En el cupo (top10_cupo = 1)": f"{int(df['top10_cupo'].sum()):,}",
                           "Corte": str(df["corte"].iloc[0])}
        elif not errores:
            resumen = {"Filas": f"{len(df):,}"}
    return errores, avisos, resumen


def guardar(carpeta, clave, contenido):
    """Guarda `contenido` (bytes ya validados) como archivo vigente; respalda el anterior."""
    destino = ruta(carpeta, clave)
    if destino.exists():
        resp = _carpeta_respaldo(carpeta)
        resp.mkdir(exist_ok=True)
        marca = datetime.now().strftime("%Y%m%d-%H%M%S")
        shutil.copy2(destino, resp / f"{destino.stem}__{marca}.csv")
    destino.write_bytes(contenido)


def respaldos(carpeta, clave):
    """Respaldos de ese archivo, del más viejo al más reciente."""
    stem = ruta(carpeta, clave).stem
    return sorted(_carpeta_respaldo(carpeta).glob(f"{stem}__*.csv"))


def restaurar(carpeta, clave):
    """Vuelve al archivo anterior (el último respaldo). Devuelve True si había algo que restaurar."""
    r = respaldos(carpeta, clave)
    if not r:
        return False
    shutil.copy2(r[-1], ruta(carpeta, clave))
    r[-1].unlink()
    return True


def modificado(carpeta, clave):
    """Fecha y hora de la última modificación del archivo vigente."""
    return datetime.fromtimestamp(ruta(carpeta, clave).stat().st_mtime)