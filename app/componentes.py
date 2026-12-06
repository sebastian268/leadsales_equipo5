"""Componentes reutilizables del tablero Churn Engine · LeadSales.

Cada componente es una función que dibuja un elemento de la interfaz y no conoce los datos del
negocio: recibe lo que debe mostrar. Así el mismo botón, tarjeta o gráfica se usa en las cuatro
pantallas y un cambio de estilo se hace en un solo lugar.

Componentes:
  inyectar_estilos()   estilos CSS comunes (botones del menú cuadrados)
  boton_menu()         un botón del menú lateral
  menu_lateral()       el menú completo (logo opcional + botones); devuelve la pantalla activa
  encabezado()         título y subtítulo de pantalla
  fila_kpis()          fila de indicadores
  grafica_linea()      línea con el valor escrito en cada punto
  grafica_barras()     barras horizontales o verticales con el valor escrito en cada barra
  tabla()              tabla de datos
  campo_porcentaje()   campo para escribir un porcentaje
  seccion()            título de sección con «?» de ayuda
  tarjeta_texto()      bloque de texto con título (razón de la alerta, acción sugerida)
  nota()               texto aclaratorio (caption, info o warning)
  aviso_datos()        avisos de datos actualizados (pantalla principal)
  panel_carga()        panel «Actualizar datos» (barra lateral): validar, guardar y restaurar CSV
  boton_ayuda()        botón «Cómo usar» con ventana emergente
  campo_cantidad()     campo numérico para «cuántas filas mostrar» (se escribe o se usa + y −)
  selector_periodo()   dos listas «desde / hasta» de meses, con validación
"""
from pathlib import Path

import plotly.express as px
import streamlit as st

# Paleta: azul = dato principal, gris = contexto, naranja = riesgo/alerta (único color de alerta)
AZUL, GRIS, ALERTA = "#1F5FAF", "#8A94A0", "#E4572E"


# ---------------------------------------------------------------------------
# Estilos y menú
# ---------------------------------------------------------------------------
def inyectar_estilos():
    """Botones del menú lateral cuadrados; la pantalla activa va en azul y en negritas."""
    st.markdown(
        """<style>
        section[data-testid="stSidebar"] [class*="st-key-menu_"] button {
            border-radius: 2px; min-height: 52px; text-align: left; justify-content: flex-start;
            font-weight: 500; border: 1px solid #C9D1D9; }
        section[data-testid="stSidebar"] [class*="st-key-menu_"] button[kind="primary"] { font-weight: 700; }
        </style>""",
        unsafe_allow_html=True,
    )


def boton_menu(nombre, activa, clave):
    """Un botón del menú. Devuelve True si se pulsó. La pantalla activa se pinta con el estilo primario."""
    return st.button(nombre, key=clave, use_container_width=True, type="primary" if activa else "secondary")


def menu_lateral(paginas, estado="pagina", titulo="MENÚ", pie=None, logo=None):
    """Menú lateral con un botón por pantalla. Guarda la pantalla activa en st.session_state[estado] y la devuelve.

    `logo` es la ruta de una imagen que se muestra hasta arriba de la barra lateral (si existe)."""
    if estado not in st.session_state:
        st.session_state[estado] = paginas[0]
    with st.sidebar:
        if logo is not None and Path(logo).exists():
            st.image(str(logo))
        st.markdown(f"## {titulo}")
        for nombre in paginas:
            if boton_menu(nombre, st.session_state[estado] == nombre, f"menu_{nombre}"):
                st.session_state[estado] = nombre
                st.rerun()
        if pie:
            st.caption(pie)
    return st.session_state[estado]


def encabezado(titulo, subtitulo):
    """Título de la pantalla y una línea que explica para qué sirve."""
    st.title(titulo)
    st.caption(subtitulo)


# ---------------------------------------------------------------------------
# Indicadores y texto
# ---------------------------------------------------------------------------
def fila_kpis(items):
    """Fila de indicadores. `items` es una lista de (etiqueta, valor, ayuda); la ayuda puede ser None."""
    for col, (etiqueta, valor, ayuda) in zip(st.columns(len(items)), items):
        col.metric(etiqueta, valor, help=ayuda)


def seccion(titulo, ayuda=None, nivel=4):
    """Título de sección. Si hay `ayuda`, muestra un «?» que explica el bloque al pasar el cursor."""
    st.markdown(f"{'#' * nivel} {titulo}" if nivel else f"**{titulo}**", help=ayuda)


def tarjeta_texto(titulo, cuerpo, pie=None, ayuda=None):
    """Bloque con título en negritas, un texto principal y un pie más pequeño (con «?» opcional)."""
    st.markdown(f"**{titulo}**", help=ayuda)
    st.write(cuerpo)
    if pie:
        st.caption(pie)


def nota(texto, tipo="caption"):
    """Texto aclaratorio: 'caption' (discreto), 'info' (recuadro azul) o 'warning' (recuadro amarillo)."""
    {"caption": st.caption, "info": st.info, "warning": st.warning}[tipo](texto)


# ---------------------------------------------------------------------------
# Gráficas (Plotly)
# ---------------------------------------------------------------------------
def _titulo(titulo, ayuda):
    """Con ayuda, el título se dibuja arriba con un «?» (tooltip) y se quita del interior de la gráfica."""
    if ayuda and titulo:
        st.markdown(f"**{titulo}**", help=ayuda)
        return None
    return titulo


def _estilo(fig, alto, titulo):
    fig.update_layout(height=alto, margin=dict(l=10, r=10, t=50 if titulo else 20, b=10),
                      title=dict(text=titulo, x=0, font=dict(size=15)) if titulo else None, showlegend=False)
    return fig


def grafica_linea(df, x, y, titulo=None, alto=340, color=AZUL, ayuda=None):
    """Línea con marcadores y el valor escrito sobre cada punto (el valor nunca depende del color)."""
    titulo = _titulo(titulo, ayuda)
    fig = px.line(df, x=x, y=y, markers=True, text=y, color_discrete_sequence=[color])
    fig.update_traces(textposition="top center", line=dict(width=3), marker=dict(size=9), texttemplate="%{y:,}")
    fig.update_yaxes(title=None, rangemode="tozero")
    fig.update_xaxes(title=None)
    st.plotly_chart(_estilo(fig, alto, titulo))


def grafica_barras(df, x, y, titulo=None, alto=320, horizontal=True, texto=None, orden=None, color=AZUL, rango_y=None, ayuda=None, colores=None):
    """Barras con el valor escrito en cada barra.

    horizontal=True: `x` es el valor y `y` la categoría. horizontal=False: `x` es la categoría y `y` el valor.
    `texto` es la columna con la etiqueta a mostrar (por defecto, el propio valor).
    `orden` es una lista con el orden de las categorías, de arriba hacia abajo (o de izquierda a derecha).
    `colores` es un diccionario {categoría: color} para resaltar barras (p. ej. la de alerta en naranja);
    las categorías que no estén en él usan `color`.
    """
    titulo = _titulo(titulo, ayuda)
    valor = x if horizontal else y
    categoria = y if horizontal else x
    df = df.assign(_color=df[categoria].map(colores or {}).fillna(color))
    fig = px.bar(df, x=x, y=y, orientation="h" if horizontal else "v", text=texto or valor, color="_color", color_discrete_map="identity")
    fig.update_traces(textposition="outside", cliponaxis=False)
    if horizontal:
        eje = dict(categoryorder="array", categoryarray=orden[::-1], title=None) if orden else dict(categoryorder="total ascending", title=None)
        # margen a la derecha para que la etiqueta de la barra más larga no se corte
        fig.update_layout(yaxis=eje, xaxis=dict(title=None, showticklabels=False, range=[0, df[valor].max() * 1.18]))
    else:
        fig.update_xaxes(title=None)
        fig.update_yaxes(title=None, range=rango_y)
    st.plotly_chart(_estilo(fig, alto, titulo))


# ---------------------------------------------------------------------------
# Tablas
# ---------------------------------------------------------------------------
def tabla(df, titulo=None, ayuda=None, **opciones):
    """Tabla de datos sin índice. `opciones` se pasa a st.dataframe (column_config, height…)."""
    if titulo:
        st.markdown(f"**{titulo}**", help=ayuda)
    st.dataframe(df, hide_index=True, **opciones)


# ---------------------------------------------------------------------------
# Campos de filtro
# ---------------------------------------------------------------------------
def campo_cantidad(etiqueta, maximo, inicial, paso, objeto="los elementos de los filtros"):
    """Campo para elegir cuántas filas mostrar: se escribe la cantidad o se usa + y −.

    Mínimo 1; máximo `maximo` (lo que hay disponible con los filtros). Si hay menos que `inicial`,
    empieza en `maximo`. Devuelve un entero. Requiere maximo >= 1 (quien lo llama avisa si no hay datos).
    """
    return int(st.number_input(etiqueta, min_value=1, max_value=maximo, value=min(inicial, maximo), step=paso,
                               help=f"Escribe una cantidad o usa + y − para cambiarla. Máximo: {maximo:,} ({objeto})."))


def campo_porcentaje(etiqueta, inicial=0, minimo=0, maximo=100, paso=1, ayuda=None, clave=None):
    """Campo para escribir un porcentaje entero (o usar + y −). Devuelve el valor como proporción (0 a 1)."""
    ayuda = ayuda or "Escribe un porcentaje o usa + y −."
    v = st.number_input(etiqueta, min_value=minimo, max_value=maximo, value=inicial, step=paso, help=f"{ayuda} Rango: {minimo}–{maximo} %.", key=clave)
    return v / 100


def selector_periodo(periodos, formato, col_desde, col_hasta):
    """Dos listas, «desde» y «hasta», con los meses disponibles (se elige o se escribe para buscar).

    `periodos` es la lista ordenada de meses; `formato` convierte un mes en texto; `col_desde` y `col_hasta`
    son las columnas donde se dibuja cada lista. Por defecto abarca todos los meses. Validación: el mes
    inicial no puede ser posterior al final; si lo es, muestra un error y devuelve None.
    """
    ayuda = "Elige un mes de la lista o escribe para buscarlo."
    ini = col_desde.selectbox("Periodo: desde", periodos, index=0, format_func=formato, help=ayuda)
    fin = col_hasta.selectbox("Periodo: hasta", periodos, index=len(periodos) - 1, format_func=formato, help=ayuda)
    if ini > fin:
        st.error(f"El mes inicial ({formato(ini)}) no puede ser posterior al mes final ({formato(fin)}). Cambia «desde» o «hasta».")
        return None
    return ini, fin


# ---------------------------------------------------------------------------
# Actualizar datos (cargar un CSV nuevo)
# ---------------------------------------------------------------------------
def aviso_datos(carpeta, cargas):
    """Avisos en la pantalla principal: resultado de la última carga y si hay datos actualizados."""
    if "aviso_carga" in st.session_state:
        st.success(st.session_state.pop("aviso_carga"))
    cambiados = [cargas.ARCHIVOS[k]["etiqueta"] for k in cargas.ARCHIVOS if cargas.respaldos(carpeta, k)]
    if cambiados:
        st.info("Se están mostrando datos actualizados: " + ", ".join(cambiados) + ". Puedes volver a los anteriores en «Actualizar datos» (barra lateral).")


def panel_carga(carpeta, cuentas_validas, cargas):
    """Panel plegable (va en la barra lateral, debajo del menú) para actualizar los CSV del tablero con la misma plantilla.

    Flujo: elegir archivo -> subirlo -> el panel lo valida contra la plantilla -> «Guardar y usar».
    Al guardar, el archivo anterior se respalda y el nuevo queda como el predeterminado para todos
    los que abran el tablero. «Volver al anterior» deshace el último cambio.
    `cargas` es el módulo cargas.py (reglas de validación, guardado y respaldo).
    """
    with st.expander("Actualizar datos (cargar un CSV nuevo)"):
        clave = st.selectbox("Archivo a actualizar", list(cargas.ARCHIVOS), format_func=lambda k: cargas.ARCHIVOS[k]["etiqueta"])
        info = cargas.ARCHIVOS[clave]
        if info.get("nota"):
            st.info(info["nota"])
        st.caption(f"Reemplaza `{info['archivo']}`. Debe tener las mismas columnas que la plantilla: "
                   + ", ".join(info["columnas"]) + ".")
        c1, c2 = st.columns(2)
        c1.download_button("Descargar plantilla", cargas.plantilla(clave), file_name=f"plantilla_{info['archivo']}", mime="text/csv")
        n_resp = len(cargas.respaldos(carpeta, clave))
        if c2.button("Volver al anterior", disabled=n_resp == 0, help="Deshace la última actualización de este archivo." if n_resp else "No hay una versión anterior."):
            cargas.restaurar(carpeta, clave)
            st.cache_data.clear()
            st.session_state["aviso_carga"] = f"Se restauró la versión anterior de {info['archivo']}."
            st.rerun()

        n = st.session_state.get("n_subida", 0)
        archivo = st.file_uploader("Subir CSV nuevo", type="csv", key=f"subida_{clave}_{n}")
        if archivo is None:
            return
        contenido = archivo.getvalue()
        df, error = cargas.leer(contenido)
        if error:
            st.error(error)
            return
        errores, avisos, resumen = cargas.validar(clave, df, cuentas_validas)
        for e in errores:
            st.error(e)
        for a in avisos:
            st.warning(a)
        if errores:
            st.caption("No se guardó nada. Corrige el archivo y vuelve a subirlo.")
            return
        st.success("El archivo cumple la plantilla. " + " · ".join(f"{k}: {v}" for k, v in resumen.items()))
        if st.button("Guardar y usar estos datos", type="primary"):
            cargas.guardar(carpeta, clave, contenido)
            st.cache_data.clear()
            st.session_state["n_subida"] = n + 1
            st.session_state["aviso_carga"] = f"Listo: {info['archivo']} se actualizó. El anterior quedó respaldado."
            st.rerun()


# ---------------------------------------------------------------------------
# Ayuda
# ---------------------------------------------------------------------------
def boton_ayuda(texto_boton, titulo, contenido_md):
    """Botón que abre una ventana emergente con instrucciones (texto en markdown)."""
    @st.dialog(titulo, width="large")
    def _ventana():
        st.markdown(contenido_md)

    if st.button(texto_boton, key="boton_ayuda", use_container_width=True):
        _ventana()