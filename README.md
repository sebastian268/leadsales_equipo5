# Churn Engine · LeadSales

*Equipo 5 · La Estrella Roja de Querétaro*

## Integrantes

- Omar López Robles
- Santiago (apellidos)
- Esteban Osuna (apellidos)
- Sebastián Acosta (apellidos)

## Problema de negocio y alcance

LeadSales pierde cuentas (workspaces) cada mes y su equipo de Customer Success solo puede revisar un número limitado de ellas. Este proyecto responde: *¿qué cuentas activas tienen mayor probabilidad de darse de baja en los próximos 30 días y a cuáles conviene dar seguimiento primero?*

- *Unidad de análisis:* cuenta (workspace). *Horizonte:* 30 días desde el corte (31-oct-2026). Ambos se muestran en la interfaz.
- *Entrega:* un tablero de Streamlit con análisis operativo de la fricción de soporte (tickets), resultados del modelo (probabilidades calibradas, Top-K por capacidad, arquetipos, explicación básica) y una cola de revisión priorizada.
- *Fuera de alcance:* medir si intervenir retiene a la cuenta (diseñado como piloto A/B, no ejecutado); automatizar acciones; predecir motivos de cancelación.

## Tecnología y justificación del modelado

| Decisión | Justificación |
|---|---|
| *Gradient Boosting poco profundo* (HistGradientBoostingClassifier) | Captura relaciones no lineales con tablas de ~100 variables y maneja valores faltantes; supera a la regresión logística de referencia en la validación temporal. |
| *Regresión logística como referencia* | Modelo base interpretable para saber cuánto aporta el modelo final. |
| *Calibración de Platt* | Las probabilidades deben leerse como riesgo real a 30 días (se evalúa con Brier). |
| *Validación temporal* (entrena con meses anteriores, prueba ago–sep 2026) | Evita fuga de datos: nunca se usa información posterior al corte para predecir. |
| *Top-K por capacidad* | El equipo revisa K cuentas al mes; se ordena por riesgo y se corta por capacidad (en el tablero K y la probabilidad mínima son ajustables). |
| *Streamlit* | Permite un tablero interactivo en Python puro, con el mismo código de datos que los notebooks. |

### Librerías (todas en requirements.txt)

| Librería | Para qué se usa |
|---|---|
| streamlit | Interfaz del tablero: pantallas, filtros, campos y controles interactivos. |
| pandas | Lectura y transformación de los CSV (tickets, puntajes, perfil de cuentas). |
| numpy | Cálculo numérico (logit, ranking, probabilidades). |
| plotly | Gráficas interactivas (cursor con valores, zoom). |
| scikit-learn | Define y ejecuta el pipeline del modelo guardado; *la versión debe ser la misma con la que se guardó* (1.9.1). |
| joblib | Carga el modelo serializado (models/modelo_churn.joblib). |

## Limitaciones y supuestos

- El modelo *ordena riesgo*; no mide si actuar retiene a la cuenta (eso lo medirá el piloto A/B).
- Con un cupo Top-10 % (K = 206) se captura alrededor de un tercio de las bajas: cerca de dos terceras partes escapan al cupo. Un puntaje bajo no significa cuenta segura.
- Los tickets solo traen marcas de tiempo y el cierre está *censurado* (foto tomada poco después de abrirlos): «sin cierre registrado» no equivale a «sin resolver».
- La importancia de variables describe qué usa el modelo, *no causas*. Las reglas de acción (R-01…) son hipótesis candidatas.
- Las cifras dependen de la corrida del notebook de modelado que generó models/ y data/bi_*.csv.

## Estructura del repositorio

```
├── README.md
├── requirements.txt
├── .streamlit/config.toml     tema del tablero
├── app/
│   ├── app.py                 pantallas y navegación
│   ├── modelo.py              carga del modelo y cálculo de probabilidades
│   ├── leadsales_bi.py        lógica de datos (la misma del notebook de visualizaciones)
│   ├── componentes.py         componentes de interfaz reutilizables
│   ├── cargas.py              validación y respaldo de CSV nuevos
│   └── assets/                logotipo
├── data/                      datos procesados y salidas del modelo (CSV)
├── models/modelo_churn.joblib modelo serializado (la app lo carga; no reentrena)
├── notebooks/
│   ├── LeadSales_Modelado_Evaluacion_Equipo5.ipynb      entrena, evalúa y exporta el modelo
│   ├── LeadSales_Modelado_Generico_Equipo5.ipynb        mismo modelado, sin fechas fijas (corre con otros datos)
│   └── LeadSales_Evidencia5_Visualizaciones_Equipo5.ipynb  EDA y visualizaciones con Plotly
└── docs/                      diccionario de datos
```

## Instalación y ejecución (solo en ambiente de prueba)

bash
git clone <url-del-repositorio>
cd <carpeta-del-repositorio>
python3 -m venv .venv && source .venv/bin/activate      # opcional
pip install -r requirements.txt
streamlit run app/app.py


Se abre en http://localhost:8501. Se ejecuta desde la *raíz* del repositorio.

## Pantallas

| Pantalla | Contenido |
|---|---|
| Inicio | KPI históricos y de riesgo, resumen de soporte. |
| Análisis de incidencias | Tiempos de primera respuesta, tickets sin respuesta humana, cuentas recurrentes (filtros de periodo y plan). |
| Vista de cuenta | Datos, soporte, actividad e historial de tickets de una cuenta. |
| Alertas y priorización | Capacidad *K* y probabilidad mínima ajustables, filtros por plan y arquetipo, KPI, tabla Top-K, detalle de cuenta con razón y acción sugerida. |
| Modelo | Métricas con IC 95 %, importancia de variables, sensibilidad a la capacidad, explicación de una cuenta, justificación y límites. |

## Reproducir el modelo

Hay dos notebooks de modelado:

| Notebook | Cuándo usarlo |
|---|---|
| `LeadSales_Modelado_Evaluacion_Equipo5.ipynb` | Versión de la entrega. Tiene los cortes y fechas fijos, así que solo funciona con el paquete de datos actual (corte 31-oct-2026). |
| `LeadSales_Modelado_Generico_Equipo5.ipynb` | Mismo modelado, sin fechas escritas a mano: el corte a puntuar es el último mes del panel, los cortes de entrenamiento y prueba salen de ahí y los archivos de salida llevan la fecha del corte en el nombre. Sirve para correr con datos de otros meses con el mismo esquema de columnas. |

Pasos:

1. Abrir el notebook (Colab o Jupyter) con los CSV del paquete de datos.
2. Ejecutar todo: exporta `bi_scores_corte_*.csv`, `bi_metricas_modelo.csv`, `bi_sensibilidad_capacidad.csv`, `features_corte_*.csv` y `models/modelo_churn.joblib`.
3. Copiar los CSV a `data/` y el modelo a `models/`, y reiniciar la app.

Límites de la versión genérica: necesita el mismo esquema de columnas y al menos 7 meses de panel, y `MASS_DAYS` (días de una desconexión masiva propia del paquete original) debe revisarse con otros datos. Se probó con el paquete actual, donde reproduce las mismas cifras que el original, pero no con otro corte.

## Actualizar datos desde el tablero

En la barra lateral, «Actualizar datos» valida un CSV nuevo (columnas, tipos, cuentas), lo guarda como predeterminado y respalda el anterior en data/respaldo/ (no se sube al repositorio). «Cómo usar este tablero» explica el flujo completo.
