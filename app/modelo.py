"""modelo.py · Carga del modelo serializado y cálculo de probabilidades de baja.

La app NO reentrena: carga el artefacto `models/modelo_churn.joblib` (generado por el notebook de modelado) y puntúa
la tabla de variables al corte (`data/features_corte_*.csv`). El artefacto es un diccionario con:
  modelo            pipeline de scikit-learn (preprocesamiento + Gradient Boosting reajustado con todos los cortes etiquetados)
  calibrador_platt  regresión logística que calibra la probabilidad (Platt, aprendida con predicciones fuera de muestra)
  columnas          variables de entrada que espera el pipeline
  campeon, corte, horizonte_dias, unidad, sklearn   metadatos
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd


def cargar_artefacto(ruta):
    """Carga el artefacto. Devuelve (artefacto, aviso): si no se puede cargar, artefacto es None y aviso dice por qué."""
    ruta = Path(ruta)
    if not ruta.exists():
        return None, f"No se encontró el modelo en {ruta.name}."
    try:
        art = joblib.load(ruta)
    except Exception as exc:
        return None, f"No se pudo cargar el modelo ({type(exc).__name__}). Revisa que la versión de scikit-learn sea la misma con la que se guardó."
    import sklearn
    if art.get("sklearn") and art["sklearn"] != sklearn.__version__:
        return art, f"El modelo se guardó con scikit-learn {art['sklearn']} y aquí hay {sklearn.__version__}; los resultados podrían variar."
    return art, None


def _logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


def puntuar(art, features):
    """Probabilidad calibrada de baja a 30 días de cada cuenta. Devuelve una Serie indexada por account_id."""
    faltan = [c for c in art["columnas"] if c not in features.columns]
    if faltan:
        raise ValueError("Faltan variables en la tabla de entrada: " + ", ".join(faltan[:8]))
    X = features[art["columnas"]]
    crudo = art["modelo"].predict_proba(X)[:, 1]
    p = art["calibrador_platt"].predict_proba(_logit(crudo))[:, 1]
    return pd.Series(p, index=features["account_id"].values, name="p_baja_30d")


def aplicar_puntajes(scores, p, n_tiers=None):
    """Sustituye la probabilidad de la tabla de puntajes por la calculada por el modelo y recalcula el ranking.

    Devuelve (tabla, coincide): `coincide` indica si la probabilidad calculada es igual a la del CSV (tolerancia 1e-6).
    """
    s = scores.copy()
    s["p_csv"] = s["p_baja_30d"]
    s["p_baja_30d"] = s["account_id"].map(p)
    coincide = bool((s["p_baja_30d"] - s["p_csv"]).abs().max() < 1e-6)
    s = s.sort_values(["p_baja_30d", "account_id"], ascending=[False, True]).reset_index(drop=True)
    s["rank_riesgo"] = np.arange(1, len(s) + 1)
    s["percentil_riesgo"] = 1 - (s["rank_riesgo"] - 1) / len(s)
    s["p_x_mrr"] = s["p_baja_30d"] * s["mrr_usd"]
    return s.drop(columns="p_csv"), coincide