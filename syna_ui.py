"""
SYNA Tracking - Interfaz Streamlit (módulo único, consolidado)

Todo el contenido de esta pantalla vive dentro de st.container(key="syna_root"),
que Streamlit renderiza como un <div class="... st-key-syna_root ...">
envolviendo realmente a los widgets hijos en el DOM. Todo el CSS de este
módulo está prefijado con ".st-key-syna_root" para que NUNCA se filtre
al sidebar ni al resto de la app Hawk. No definir aquí st.set_page_config()
(ya existe uno en app.py) ni CSS a nivel de módulo (fuera de una función):
eso se ejecuta en el import y contamina toda la app.
"""

import streamlit as st
import pandas as pd
import uuid
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit
from syna_db import (
    crear_invoice, obtener_invoices, eliminar_invoice, actualizar_invoice,
    crear_payment, obtener_payments, obtener_payment, eliminar_payment, actualizar_payment,
    crear_mapping, crear_invoice_credit_mapping,
    crear_credit, obtener_credits, eliminar_credit, actualizar_credit,
    calcular_balance_syna, obtener_proximos_vencimientos,
    obtener_audit_log, exportar_backup_excel, TOLERANCIA_SALDO
)

CONTAINER_KEY = "syna_root"


def _fmt_monto(valor, decimales=0):
    """Formatea un monto con separador de miles '.' y decimal ',' (formato
    local), en vez del '{:,}' de Python que da miles con ',' y decimal '.'
    Se arma con el formato de Python y después se intercambian los
    símbolos, en vez de armar el separador a mano, para no reimplementar
    el redondeo y el padding de decimales."""
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _fmt_fecha(fecha_iso):
    """Convierte 'YYYY-MM-DD' (o un datetime ISO) a 'DD/MM/AAAA'."""
    if not fecha_iso:
        return "—"
    try:
        return datetime.fromisoformat(str(fecha_iso)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(fecha_iso)


def _fmt_fecha_hora(timestamp_iso):
    """Convierte un timestamp ISO completo a 'DD/MM/AAAA HH:MM'."""
    if not timestamp_iso:
        return "—"
    try:
        return datetime.fromisoformat(str(timestamp_iso)).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return str(timestamp_iso)


_MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
          "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]


def _selector_mes_facturacion(key_prefix, valor_actual=None):
    """Selector Mes + Año de facturación. Guarda/lee como 'YYYY-MM' (texto
    ordenable). Se usa en FC y NC, nunca en ODP."""
    anio_actual = datetime.now().year
    anios = list(range(anio_actual - 2, anio_actual + 2))

    mes_idx = 0
    anio_default = anio_actual
    if valor_actual:
        try:
            anio_str, mes_str = str(valor_actual).split("-")
            anio_default = int(anio_str)
            mes_idx = int(mes_str) - 1
        except (ValueError, IndexError):
            pass
    if anio_default not in anios:
        anios.append(anio_default)
        anios.sort()

    col1, col2 = st.columns(2)
    with col1:
        mes_sel = st.selectbox("Mes de facturación", _MESES, index=mes_idx, key=f"{key_prefix}_mes")
    with col2:
        anio_sel = st.selectbox("Año", anios, index=anios.index(anio_default), key=f"{key_prefix}_anio")

    return f"{anio_sel}-{_MESES.index(mes_sel) + 1:02d}"


def _fmt_mes_facturacion(valor):
    """Convierte 'YYYY-MM' a 'Septiembre 2026' para mostrar. '—' si vacío."""
    if not valor:
        return "—"
    try:
        anio_str, mes_str = str(valor).split("-")
        return f"{_MESES[int(mes_str) - 1]} {anio_str}"
    except (ValueError, IndexError):
        return str(valor)
SCOPE = f".st-key-{CONTAINER_KEY}"


def _estilos():
    """CSS scoped exclusivamente al contenedor SYNA. Nunca selectores desnudos."""
    st.markdown(f"""
    <style>
        {SCOPE} {{
            --primary: #4255FF;
            --primary-dark: #2F3FCC;
            --accent: #F5384E;
            --success: #12B76A;
            --bg-section: #F6F7FB;
            --text-h1: #282E3E;
            --text-h2: #2E3856;
            --text-h3: #2E3856;
            --text-body: #586380;
            --text-light: #586380;
            --border: #D9DDE8;
            --debe-bg: #FDEAEC;
            --debe-text: #C81E3A;
            --haber-bg: #E7F9EF;
            --haber-text: #0A8F53;
            max-width: 1100px;
            margin: 0 auto;
        }}

        {SCOPE} h1 {{
            color: var(--text-h1) !important;
            font-size: 28px !important;
            font-weight: 700 !important;
            margin: 0 0 4px 0 !important;
        }}

        {SCOPE} h2 {{
            color: var(--text-h2) !important;
            font-size: 20px !important;
            font-weight: 700 !important;
            margin: 4px 0 12px 0 !important;
        }}

        {SCOPE} h3 {{
            color: var(--text-h3) !important;
            font-size: 13px !important;
            font-weight: 700 !important;
            text-transform: uppercase;
            letter-spacing: 0.6px;
            margin: 4px 0 10px 0 !important;
        }}

        {SCOPE} p {{
            color: var(--text-body) !important;
            font-size: 14px !important;
        }}

        {SCOPE} .syna-banner {{
            background: linear-gradient(135deg,#4255FF 0%,#6A4CFF 55%,#8AA0FF 100%);
            border-radius: 22px;
            padding: 26px 28px;
            margin-bottom: 20px;
            color: white;
            box-shadow: 0 20px 48px rgba(66,85,255,.30);
            position: relative;
            overflow: hidden;
        }}

        {SCOPE} .syna-banner h1 {{
            color: white !important;
        }}

        {SCOPE} .syna-banner p {{
            color: #DBEAFE !important;
            margin: 0 !important;
        }}

        {SCOPE} .syna-form-box {{
            background-color: var(--bg-section);
            border: 1px solid var(--border);
            border-radius: 16px;
            padding: 18px 20px;
            margin-bottom: 16px;
        }}

        {SCOPE} label {{
            color: var(--text-h3) !important;
            font-weight: 600 !important;
            font-size: 12px !important;
        }}

        {SCOPE} .stButton > button {{
            background: linear-gradient(135deg,#4255FF,#6A4CFF) !important;
            color: white !important;
            font-weight: 600 !important;
            border-radius: 200px !important;
            border: none !important;
            padding: 8px 20px !important;
            box-shadow: 0 6px 14px rgba(66,85,255,.24) !important;
            transition: transform .2s ease !important;
        }}

        {SCOPE} .stButton > button * {{
            color: white !important;
        }}

        {SCOPE} .stButton > button:hover {{
            background-color: var(--primary-dark) !important;
        }}

        {SCOPE} .stButton > button:hover * {{
            color: white !important;
        }}

        {SCOPE} .syna-card {{
            background: #FFFFFF;
            border: 1px solid var(--border);
            border-radius: 18px;
            padding: 16px 18px;
            box-shadow: 0 2px 8px rgba(40,46,62,.06);
        }}

        {SCOPE} .syna-card-label {{
            font-size: 11px;
            color: var(--text-light);
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.6px;
            margin-bottom: 6px;
        }}

        {SCOPE} .syna-card-value {{
            font-size: 24px;
            font-weight: 700;
            color: var(--text-h1);
        }}

        {SCOPE} .syna-card-value.positive {{ color: var(--accent) !important; }}
        {SCOPE} .syna-card-value.negative {{ color: var(--success) !important; }}

        {SCOPE} .syna-card-total {{
            text-align: center;
            padding: 24px;
            margin-bottom: 12px;
            border-width: 2px;
        }}

        {SCOPE} .syna-card-value-big {{
            font-size: 42px;
            font-weight: 800;
            color: var(--text-h1);
        }}

        {SCOPE} .syna-card-value-big.positive {{ color: var(--accent) !important; }}
        {SCOPE} .syna-card-value-big.negative {{ color: var(--success) !important; }}
        {SCOPE} .syna-card-value.neutral  {{ color: var(--primary) !important; }}

        {SCOPE} .syna-table {{
            width: 100%;
            border-collapse: collapse;
            margin: 10px 0 16px 0;
            font-size: 13px;
            background: white;
            border: 1px solid var(--border);
            border-radius: 16px;
            overflow: hidden;
            box-shadow: 0 2px 8px rgba(40,46,62,.06);
        }}

        {SCOPE} .syna-table th {{
            background: linear-gradient(90deg,#12183099,var(--primary));
            color: white;
            padding: 10px 12px;
            text-align: left;
            font-weight: 700;
            font-size: 11px;
            text-transform: uppercase;
            border-bottom: 1px solid var(--border);
        }}

        {SCOPE} .syna-table td {{
            padding: 10px 12px;
            border-bottom: 1px solid var(--border);
            color: var(--text-body);
        }}

        {SCOPE} .syna-badge {{
            padding: 3px 9px;
            border-radius: 999px;
            font-size: 11px;
            font-weight: 700;
            display: inline-block;
        }}

        {SCOPE} .syna-badge-verde {{ background: #DCFCE7; color: #15803D; }}
        {SCOPE} .syna-badge-rojo  {{ background: #FEE2E2; color: #B91C1C; }}
        {SCOPE} .syna-badge-ambar {{ background: #FEF3C7; color: #92400E; }}

        {SCOPE} .syna-debe  {{ background: var(--haber-bg); color: var(--haber-text); font-weight: 700; }}
        {SCOPE} .syna-haber {{ background: var(--debe-bg);  color: var(--debe-text);  font-weight: 700; }}

        {SCOPE} .syna-filters {{
            background: #EDEFFF;
            border: 1px solid var(--border);
            border-radius: 16px;
            padding: 16px 18px;
            margin-bottom: 18px;
        }}

        {SCOPE} .syna-filters h3 {{
            color: var(--primary-dark) !important;
            margin-top: 0 !important;
        }}

        {SCOPE} .syna-alert {{
            background: #FFFBEB;
            border: 1px solid #FDE68A;
            border-left: 4px solid #F59E0B;
            border-radius: 8px;
            padding: 10px 14px;
            font-size: 13px;
            color: #92400E;
            margin-bottom: 14px;
        }}

        {SCOPE} .stTabs [data-baseweb="tab"] {{
            font-weight: 600 !important;
        }}
    </style>
    """, unsafe_allow_html=True)


def _link_cintia():
    """Construye el link real de acceso viewer, usando la URL real del servidor."""
    if "syna_access_token" not in st.session_state:
        st.session_state.syna_access_token = str(uuid.uuid4())[:12]
    if "syna_password" not in st.session_state:
        st.session_state.syna_password = "SYNA2024"

    try:
        parts = urlsplit(st.context.url)
        base = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    except Exception:
        base = ""

    token = st.session_state.syna_access_token
    password = st.session_state.syna_password
    link = f"{base}?role=viewer&token={token}" if base else f"?role=viewer&token={token}"
    return link, password, base


def pantalla_syna_admin():
    """Pantalla principal SYNA para Dai (acceso completo)."""
    with st.container(key=CONTAINER_KEY):
        _estilos()

        st.markdown("""
        <div class="syna-banner">
            <h1>Cobranzas SYNA</h1>
            <p>Gestión de comprobantes, pagos y balance del cliente VIP</p>
        </div>
        """, unsafe_allow_html=True)

        col_backup1, col_backup2 = st.columns([4, 1.4])
        with col_backup2:
            try:
                st.download_button(
                    "💾 Descargar backup",
                    data=exportar_backup_excel(),
                    file_name=f"backup_syna_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    help="Descarga un Excel con todas las facturas, NC, órdenes de pago y aplicaciones registradas hasta ahora."
                )
            except Exception as e:
                st.caption(f"Backup no disponible: {e}")

        tab_comprobantes, tab_balance, tab_historico = st.tabs([
            "Comprobantes", "Balance", "Histórico"
        ])

        with tab_comprobantes:
            _tab_comprobantes()

        with tab_balance:
            _tab_balance()

        with tab_historico:
            _tab_historico()

        st.markdown("---")
        st.markdown("### Acceso Cobranzas (Cintia)")

        link, password, base = _link_cintia()

        if not base:
            st.warning("No se pudo detectar la URL del servidor automáticamente. Copiá la URL de la barra del navegador y agregá manualmente: `?role=viewer&token=...`")

        col1, col2 = st.columns([1, 1])
        with col1:
            st.write("**Link de acceso:**")
            st.code(link, language="text")
        with col2:
            st.write("**Contraseña:**")
            st.code(password, language="text")


def _ocultar_chrome_streamlit():
    """Oculta el menú hamburguesa, toolbar y footer nativos de Streamlit.

    Esto es lo único alcanzable por CSS desde acá: son elementos que viven
    en el mismo documento que la app. El "ícono de cuenta" que Streamlit
    Community Cloud puede superponer para el dueño del deployment (el
    selector rápido entre apps del mismo workspace) es un widget inyectado
    por la PLATAFORMA de hosting, fuera de este documento — ningún CSS o
    JS de la app puede alcanzarlo ni ocultarlo. Ese widget solo aparece
    cuando el navegador tiene una sesión iniciada en streamlit.io con la
    cuenta dueña del deployment; un visitante sin esa sesión (el caso
    normal de Cintia) no debería verlo nunca.
    """
    st.markdown("""
    <style>
        #MainMenu, header, footer,
        [data-testid="stToolbar"], [data-testid="stStatusWidget"],
        [data-testid="stDecoration"] {
            visibility: hidden !important;
            height: 0 !important;
        }
    </style>
    """, unsafe_allow_html=True)


def pantalla_syna_viewer():
    """Pantalla SOLO lectura para Cintia - únicamente Balance."""
    _ocultar_chrome_streamlit()
    with st.container(key=CONTAINER_KEY):
        _estilos()

        st.markdown("""
        <div class="syna-banner">
            <h1>Balance Cobranzas SYNA</h1>
            <p>Consulta de estado de cuenta (solo lectura)</p>
        </div>
        """, unsafe_allow_html=True)

        _tab_balance()


def pantalla_syna_con_autenticacion():
    """Autenticación simple para el acceso de Cintia."""
    _ocultar_chrome_streamlit()
    with st.container(key=CONTAINER_KEY):
        _estilos()

        st.markdown("""
        <div style="max-width:380px;margin:60px auto 0 auto;text-align:center;">
            <h1 style="font-size:22px !important;">Acceso Cobranzas SYNA</h1>
            <p>Ingresá la contraseña para ver el balance</p>
        </div>
        """, unsafe_allow_html=True)

        st.markdown('<div style="max-width:380px;margin:16px auto 0 auto;">', unsafe_allow_html=True)
        contraseña_correcta = st.session_state.get("syna_password", "SYNA2024")
        ingresada = st.text_input("Contraseña", type="password", label_visibility="collapsed", placeholder="Contraseña")

        if st.button("Acceder", use_container_width=True):
            if ingresada == contraseña_correcta:
                st.session_state.syna_authenticated = True
                st.rerun()
            else:
                st.error("Contraseña incorrecta")
        st.markdown('</div>', unsafe_allow_html=True)


# ============================================
# TAB: COMPROBANTES
# ============================================

def _tab_comprobantes():
    st.markdown("#### Tipo de comprobante")

    if "comprobante_tipo" not in st.session_state:
        st.session_state.comprobante_tipo = "Factura"

    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("Factura Sancor", use_container_width=True, key="type_factura"):
            st.session_state.comprobante_tipo = "Factura"
            st.rerun()
    with col2:
        if st.button("Nota de Crédito", use_container_width=True, key="type_nc"):
            st.session_state.comprobante_tipo = "NC"
            st.rerun()
    with col3:
        if st.button("Orden de Pago", use_container_width=True, key="type_odp"):
            st.session_state.comprobante_tipo = "ODP"
            st.rerun()

    tipo = st.session_state.comprobante_tipo
    st.markdown(f'<div class="syna-badge syna-badge-ambar">Cargando: {tipo}</div>', unsafe_allow_html=True)
    st.write("")

    if tipo == "Factura":
        _form_factura()
    elif tipo == "NC":
        _form_nc()
    else:
        _form_odp()

    st.markdown("---")
    st.markdown(f"#### Todos los comprobantes ({len(obtener_invoices()) + len(obtener_credits()) + len(obtener_payments())})")

    invoices = obtener_invoices()
    credits = obtener_credits()
    payments = obtener_payments()

    if not (invoices or credits or payments):
        st.info("Todavía no hay comprobantes registrados.")
        return

    fc1, fc2 = st.columns([2, 1])
    with fc1:
        busqueda = st.text_input("Buscar por número", placeholder="Ej: FC-2026-001", key="buscar_comprobante")
    with fc2:
        filtro_tipo = st.selectbox("Tipo", ["Todos", "Factura", "Nota de Crédito", "Orden de Pago"], key="filtro_tipo_comprobante")

    badge_por_estado = {
        "Pagada": ("syna-badge-verde", "Pagada"),
        "Impaga": ("syna-badge-rojo", "Impaga"),
        "Parcialmente pagada": ("syna-badge-ambar", "Parcial"),
    }

    filas = []
    for inv in invoices:
        clase, texto = badge_por_estado.get(inv["estado"], ("syna-badge-ambar", inv["estado"]))
        filas.append({
            "tipo": "FC", "id": inv["id"], "numero": inv["invoice_number"],
            "monto": inv["amount"], "fecha": inv["invoice_date"],
            "estado_texto": texto, "estado_clase": clase, "orden": inv["created_at"],
            "detalle": inv,
        })
    for cr in credits:
        # Mismos colores que el estado equivalente de una factura, para
        # que signifiquen lo mismo de un vistazo: verde = ya se usó del
        # todo (Pagada/Aplicada), ámbar = parcial, rojo = todavía nada
        # (Impaga/Disponible). Antes "Disponible" estaba en verde, lo
        # mismo que "Aplicada" - dos estados opuestos con el mismo color.
        _nc_aplicado = cr["amount"] - cr["saldo"]
        if _nc_aplicado > 0 and cr["saldo"] <= TOLERANCIA_SALDO:
            estado, clase = "Aplicada", "syna-badge-verde"
        elif _nc_aplicado > 0:
            estado, clase = "Parcial", "syna-badge-ambar"
        else:
            estado, clase = "Disponible", "syna-badge-rojo"
        filas.append({
            "tipo": "NC", "id": cr["id"], "numero": cr["credit_number"],
            "monto": cr["amount"], "fecha": cr["credit_date"],
            "estado_texto": estado, "estado_clase": clase, "orden": cr["created_at"],
            "detalle": cr,
        })
    for pago in payments:
        numero_visible = pago.get("payment_number") or f"ODP-{pago['id']}"
        filas.append({
            "tipo": "ODP", "id": pago["id"], "numero": numero_visible,
            "monto": pago["amount"], "fecha": pago["payment_date"],
            "estado_texto": "Registrada", "estado_clase": "syna-badge-verde",
            "orden": pago["created_at"], "detalle": pago,
        })

    filas.sort(key=lambda f: f["orden"], reverse=True)

    etiqueta_tipo = {"FC": "Factura", "NC": "Nota de Crédito", "ODP": "Orden de Pago"}

    if filtro_tipo != "Todos":
        tipo_a_filtrar = {v: k for k, v in etiqueta_tipo.items()}[filtro_tipo]
        filas = [f for f in filas if f["tipo"] == tipo_a_filtrar]
    if busqueda.strip():
        termino = busqueda.strip().lower()
        filas = [f for f in filas if termino in f["numero"].lower()]

    st.caption(f"Mostrando {len(filas)} comprobante(s).")
    if not filas:
        st.info("Ningún comprobante coincide con la búsqueda/filtro.")
        return

    filas_tabla = []
    for fila in filas:
        detalle = fila["detalle"]
        if fila["tipo"] in ("FC", "NC"):
            mes = _fmt_mes_facturacion(detalle.get("billing_month"))
            categoria = detalle.get("category") or "—"
        else:
            mes = "—"
            categoria = "—"
        filas_tabla.append({
            "Comprobante": fila["numero"],
            "Tipo": etiqueta_tipo[fila["tipo"]],
            "Mes facturación": mes,
            "Categoría": categoria,
            "Monto": f"$ {_fmt_monto(fila['monto'], 2)}",
            "Fecha": _fecha_a_date(fila["fecha"]),
            "Estado": fila["estado_texto"],
        })

    df_comprobantes = pd.DataFrame(filas_tabla)

    def _colorear_estado(row):
        # Mismos 3 colores para el mismo significado en FC y NC: verde =
        # ya cubierto del todo, ámbar = parcial, rojo = todavía nada.
        estilos = [""] * len(row)
        idx_estado = row.index.get_loc("Estado")
        estado = row["Estado"]
        if estado in ("Pagada", "Registrada", "Aplicada"):
            estilos[idx_estado] = "background-color: #F0FDF4; color: #15803D; font-weight: 600;"
        elif estado in ("Impaga", "Disponible"):
            estilos[idx_estado] = "background-color: #FEF2F2; color: #B91C1C; font-weight: 600;"
        else:
            estilos[idx_estado] = "background-color: #FFFBEB; color: #B45309; font-weight: 600;"
        return estilos

    if "confirmar_eliminar" not in st.session_state:
        st.session_state.confirmar_eliminar = None
    if "editando" not in st.session_state:
        st.session_state.editando = None

    st.caption("Hacé clic en una fila para editarla o eliminarla. Ordená por cualquier columna haciendo clic en su encabezado.")
    evento = st.dataframe(
        df_comprobantes.style.apply(_colorear_estado, axis=1),
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="tabla_comprobantes",
        column_config={
            "Monto": st.column_config.TextColumn("Monto"),
            "Fecha": st.column_config.DateColumn("Fecha", format="DD/MM/YYYY"),
        }
    )

    filas_seleccionadas = evento.selection.rows if evento and evento.selection else []

    if filas_seleccionadas:
        fila_sel = filas[filas_seleccionadas[0]]
        clave = f"{fila_sel['tipo']}_{fila_sel['id']}"

        bc1, bc2, bc3 = st.columns([2, 1, 1])
        with bc1:
            st.write(f"Seleccionado: **{fila_sel['numero']}**")
        with bc2:
            if st.button("✏️ Editar", key=f"edit_{clave}", use_container_width=True):
                st.session_state.editando = None if st.session_state.editando == clave else clave
                st.session_state.confirmar_eliminar = None
                st.rerun()
        with bc3:
            if st.button("🗑️ Eliminar", key=f"del_{clave}", use_container_width=True):
                st.session_state.confirmar_eliminar = clave
                st.session_state.editando = None
                st.rerun()

        if st.session_state.editando == clave:
            _editar_comprobante(fila_sel)

        if st.session_state.confirmar_eliminar == clave:
            st.warning(f"¿Eliminar **{fila_sel['numero']}** definitivamente? Esta acción no se puede deshacer.")
            cc1, cc2 = st.columns(2)
            with cc1:
                if st.button("Sí, eliminar", key=f"confirm_{clave}", use_container_width=True):
                    try:
                        if fila_sel["tipo"] == "FC":
                            eliminar_invoice(fila_sel["id"])
                        elif fila_sel["tipo"] == "NC":
                            eliminar_credit(fila_sel["id"])
                        else:
                            eliminar_payment(fila_sel["id"])
                        st.session_state.confirmar_eliminar = None
                        st.success(f"{fila_sel['numero']} eliminado.")
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))
            with cc2:
                if st.button("Cancelar", key=f"cancel_{clave}", use_container_width=True):
                    st.session_state.confirmar_eliminar = None
                    st.rerun()


def _fecha_a_date(fecha_iso):
    """Convierte una fecha ISO guardada en la DB a date(), para pre-poblar
    un st.date_input al editar. None si no hay fecha."""
    if not fecha_iso:
        return None
    return datetime.fromisoformat(str(fecha_iso)[:10]).date()


def _editar_comprobante(fila):
    """Despacha al editor correspondiente según el tipo de comprobante.
    Usa el mismo layout que el formulario de carga (misma disposición de
    columnas y campos) para que editar se vea igual que cargar, en vez de
    una lista de texto poco prolija."""
    st.markdown('<div class="syna-form-box">', unsafe_allow_html=True)
    if fila["tipo"] == "FC":
        _editar_factura(fila["detalle"])
    elif fila["tipo"] == "NC":
        _editar_nc(fila["detalle"])
    else:
        _editar_odp(fila["detalle"])
    st.markdown('</div>', unsafe_allow_html=True)


def _editar_factura(inv):
    st.markdown(f"**Editar factura: {inv['invoice_number']}**")
    with st.form(f"edit_fc_{inv['id']}"):
        col1, col2 = st.columns(2)
        with col1:
            numero = st.text_input("Número FC", value=inv["invoice_number"])
        with col2:
            fecha = st.date_input("Fecha", value=_fecha_a_date(inv["invoice_date"]), format="DD/MM/YYYY")

        col1, col2 = st.columns(2)
        with col1:
            monto = st.number_input("Monto ($)", min_value=0.0, step=100.0, value=float(inv["amount"]), format="%.2f")
        with col2:
            vencimiento = st.date_input("Vencimiento", value=_fecha_a_date(inv["due_date"]), format="DD/MM/YYYY")

        sellados = st.number_input("Sellados ($)", min_value=0.0, step=10.0,
                                    value=float(inv.get("fixed_stamps") or 0), format="%.2f")

        billing_month = _selector_mes_facturacion(f"editar_fc_{inv['id']}", inv.get("billing_month"))
        opciones_cat = ["", "GE", "ASS"]
        cat_actual = inv.get("category") or ""
        categoria = st.selectbox("Categoría", opciones_cat,
                                  index=opciones_cat.index(cat_actual) if cat_actual in opciones_cat else 0,
                                  key=f"categoria_editar_fc_{inv['id']}")

        email = st.text_input("Link correo (opcional)", value=inv.get("email_link") or "")
        notas = st.text_area("Notas", value=inv.get("notes") or "", height=60)

        c1, c2 = st.columns(2)
        with c1:
            guardar = st.form_submit_button("Guardar cambios", use_container_width=True)
        with c2:
            cancelar = st.form_submit_button("Cancelar", use_container_width=True)

        if guardar:
            try:
                actualizar_invoice(
                    inv["id"], numero, monto, fecha.isoformat(), vencimiento.isoformat(),
                    sellados, email, notas, billing_month, categoria
                )
                st.session_state.editando = None
                st.success(f"{numero} actualizada.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))
        if cancelar:
            st.session_state.editando = None
            st.rerun()


def _editar_nc(cr):
    st.markdown(f"**Editar NC: {cr['credit_number']}**")
    with st.form(f"edit_nc_{cr['id']}"):
        col1, col2 = st.columns(2)
        with col1:
            numero = st.text_input("Número NC", value=cr["credit_number"])
        with col2:
            fecha = st.date_input("Fecha", value=_fecha_a_date(cr["credit_date"]), format="DD/MM/YYYY")

        monto = st.number_input("Monto ($)", min_value=0.0, step=100.0, value=float(cr["amount"]), format="%.2f")
        vencimiento = st.date_input("Vencimiento (opcional)", value=_fecha_a_date(cr.get("due_date")), format="DD/MM/YYYY", key=f"vencimiento_editar_nc_{cr['id']}")
        utilizada = st.checkbox("Marcar como utilizada (informativo)", value=bool(cr.get("used")))

        billing_month = _selector_mes_facturacion(f"editar_nc_{cr['id']}", cr.get("billing_month"))
        opciones_cat = ["", "GE", "ASS"]
        cat_actual = cr.get("category") or ""
        categoria = st.selectbox("Categoría", opciones_cat,
                                  index=opciones_cat.index(cat_actual) if cat_actual in opciones_cat else 0,
                                  key=f"categoria_editar_nc_{cr['id']}")

        c1, c2 = st.columns(2)
        with c1:
            guardar = st.form_submit_button("Guardar cambios", use_container_width=True)
        with c2:
            cancelar = st.form_submit_button("Cancelar", use_container_width=True)

        if guardar:
            try:
                actualizar_credit(cr["id"], numero, monto, fecha.isoformat(), utilizada, billing_month, categoria,
                                   due_date=vencimiento.isoformat() if vencimiento else "")
                st.session_state.editando = None
                st.success(f"{numero} actualizada.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))
        if cancelar:
            st.session_state.editando = None
            st.rerun()


def _editar_odp(pago):
    numero_actual = pago.get("payment_number") or f"ODP-{pago['id']}"
    st.markdown(f"**Editar ODP: {numero_actual}**")
    with st.form(f"edit_odp_{pago['id']}"):
        col1, col2 = st.columns(2)
        with col1:
            numero = st.text_input("Número ODP", value=pago.get("payment_number") or "")
        with col2:
            fecha = st.date_input("Fecha", value=_fecha_a_date(pago["payment_date"]), format="DD/MM/YYYY")

        col1, col2 = st.columns(2)
        with col1:
            monto = st.number_input("Monto ($)", min_value=0.0, step=100.0, value=float(pago["amount"]), format="%.2f")
        with col2:
            opciones_pagador = ["SYNA", "Blisterassist"]
            idx = opciones_pagador.index(pago["payer"]) if pago["payer"] in opciones_pagador else 0
            pagador = st.selectbox("Pagador", opciones_pagador, index=idx)

        descripcion = st.text_area("Descripción", value=pago.get("description") or "", height=60)
        st.caption("Las facturas/NC ya aplicadas a esta orden no se modifican desde aquí.")

        c1, c2 = st.columns(2)
        with c1:
            guardar = st.form_submit_button("Guardar cambios", use_container_width=True)
        with c2:
            cancelar = st.form_submit_button("Cancelar", use_container_width=True)

        if guardar:
            try:
                actualizar_payment(pago["id"], numero, fecha.isoformat(), monto, pagador, descripcion)
                st.session_state.editando = None
                st.success(f"{numero or numero_actual} actualizada.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))
        if cancelar:
            st.session_state.editando = None
            st.rerun()


def _form_factura():
    with st.container():
        st.markdown('<div class="syna-form-box">', unsafe_allow_html=True)

        invoices_existentes = obtener_invoices()
        numeros_fc_existentes = {inv["invoice_number"].strip().lower() for inv in invoices_existentes}
        ultima_fc = invoices_existentes[0]["invoice_number"] if invoices_existentes else None

        with st.form("factura_form", clear_on_submit=True):
            st.markdown("**Registrar factura**")
            col1, col2 = st.columns(2)
            with col1:
                numero_fc = st.text_input("Número FC", placeholder="FC-2026-001")
                if ultima_fc:
                    st.caption(f"Última FC registrada: **{ultima_fc}**")
            with col2:
                fecha_factura = st.date_input("Fecha", format="DD/MM/YYYY")

            col1, col2 = st.columns(2)
            with col1:
                monto = st.number_input("Monto ($)", min_value=0.0, step=100.0, format="%.2f")
            with col2:
                fecha_vencimiento = st.date_input("Vencimiento", format="DD/MM/YYYY")

            col1, col2 = st.columns(2)
            with col1:
                sf = st.number_input("Sellados fijos ($)", min_value=0.0, step=10.0, value=0.0, format="%.2f")
            with col2:
                sv = st.number_input("Sellados variables ($)", min_value=0.0, step=10.0, value=0.0, format="%.2f")

            billing_month = _selector_mes_facturacion("nueva_fc")
            categoria = st.selectbox("Categoría", ["", "GE", "ASS"], key="categoria_fc")

            email = st.text_input("Link correo (opcional)")
            notas = st.text_area("Notas", height=60)

            if st.form_submit_button("Registrar factura", use_container_width=True):
                if not numero_fc or monto <= 0:
                    st.error("Número y monto son obligatorios")
                elif numero_fc.strip().lower() in numeros_fc_existentes:
                    st.error(f"⚠️ El número {numero_fc} ya fue utilizado. Elegí otro número.")
                else:
                    try:
                        crear_invoice(
                            invoice_number=numero_fc, amount=monto,
                            invoice_date=fecha_factura.isoformat(),
                            due_date=fecha_vencimiento.isoformat(),
                            fixed_stamps=sf + sv, email_link=email,
                            notes=notas, created_by="Dai",
                            billing_month=billing_month, category=categoria
                        )
                        st.success(f"{numero_fc} registrada. Ya está sumada en Balance.")
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))
        st.markdown('</div>', unsafe_allow_html=True)


def _form_nc():
    st.markdown('<div class="syna-form-box">', unsafe_allow_html=True)

    credits_existentes = obtener_credits()
    numeros_nc_existentes = {c["credit_number"].strip().lower() for c in credits_existentes}
    ultima_nc = credits_existentes[0]["credit_number"] if credits_existentes else None

    with st.form("nc_form", clear_on_submit=True):
        st.markdown("**Registrar nota de crédito**")
        col1, col2 = st.columns(2)
        with col1:
            numero_nc = st.text_input("Número NC", placeholder="NC-2026-001")
            if ultima_nc:
                st.caption(f"Última NC registrada: **{ultima_nc}**")
        with col2:
            fecha_nc = st.date_input("Fecha", format="DD/MM/YYYY")

        monto_nc = st.number_input("Monto ($)", min_value=0.0, step=100.0, format="%.2f")
        vencimiento_nc = st.date_input("Vencimiento (opcional)", value=None, format="DD/MM/YYYY", key="vencimiento_nc")
        utilizada = st.checkbox("Marcar como utilizada (informativo)")

        billing_month = _selector_mes_facturacion("nueva_nc")
        categoria = st.selectbox("Categoría", ["", "GE", "ASS"], key="categoria_nc")

        if st.form_submit_button("Registrar NC", use_container_width=True):
            if not numero_nc or monto_nc <= 0:
                st.error("Número y monto son obligatorios")
            elif numero_nc.strip().lower() in numeros_nc_existentes:
                st.error(f"⚠️ El número {numero_nc} ya fue utilizado. Elegí otro número.")
            else:
                try:
                    crear_credit(
                        credit_number=numero_nc, amount=monto_nc,
                        credit_date=fecha_nc.isoformat(), used=utilizada,
                        created_by="Dai",
                        billing_month=billing_month, category=categoria,
                        due_date=vencimiento_nc.isoformat() if vencimiento_nc else ""
                    )
                    st.success(f"{numero_nc} registrada. Ya está restando en Balance.")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
    st.markdown('</div>', unsafe_allow_html=True)


def _form_odp():
    st.markdown('<div class="syna-form-box">', unsafe_allow_html=True)
    st.markdown("**Registrar orden de pago + Aplicar a facturas/NC**")

    payments_existentes = obtener_payments()
    numeros_odp_existentes = {
        p["payment_number"].strip().lower()
        for p in payments_existentes if p.get("payment_number")
    }
    ultima_odp = next((p["payment_number"] for p in payments_existentes if p.get("payment_number")), None)

    # Datos de la ODP
    col1, col2 = st.columns(2)
    with col1:
        numero_odp = st.text_input("Número ODP", placeholder="ODP-2026-001", key="numero_odp_input")
        if ultima_odp:
            st.caption(f"Última ODP registrada: **{ultima_odp}**")
        if numero_odp and numero_odp.strip().lower() in numeros_odp_existentes:
            st.error(f"⚠️ El número {numero_odp} ya fue utilizado. Elegí otro número.")
    with col2:
        fecha_pago = st.date_input("Fecha", format="DD/MM/YYYY", key="fecha_pago_input")

    col1, col2 = st.columns(2)
    with col1:
        monto_pago = st.number_input("Monto ($)", min_value=0.0, step=100.0, format="%.2f", key="monto_pago_input")
    with col2:
        pagador = st.selectbox("Pagador", ["SYNA", "Blisterassist"], key="pagador_input")

    descripcion = st.text_area("Descripción", height=60, key="descripcion_input")

    st.markdown("---")

    # Recopilar facturas y NC con saldo pendiente
    invoices = obtener_invoices()
    credits = obtener_credits()

    # > TOLERANCIA_SALDO (no > 0): un comprobante ya saldado por una ODP
    # anterior puede quedar con un resto de centavos por redondeo, y sin
    # este margen seguía apareciendo en el desplegable aunque no tuviera
    # nada real para aplicar. Mismo criterio de "saldado" que en Balance.
    pendientes_fc = [inv for inv in invoices if inv["saldo"] > TOLERANCIA_SALDO]
    pendientes_nc = [cred for cred in credits if cred["saldo"] > TOLERANCIA_SALDO]

    # Combinar en lista única con tipo para identificarlos
    todos_pendientes = []
    for inv in pendientes_fc:
        todos_pendientes.append({
            "tipo": "FC",
            "id": inv["id"],
            "numero": inv["invoice_number"],
            "saldo": inv["saldo"],
            "data": inv
        })
    for cred in pendientes_nc:
        todos_pendientes.append({
            "tipo": "NC",
            "id": cred["id"],
            "numero": cred["credit_number"],
            "saldo": cred["saldo"],
            "data": cred
        })

    if todos_pendientes:
        st.markdown("##### Seleccionar documentos a pagar")
        st.caption("⚠️ **Selecciona al menos un documento** para ver la distribución automática y registrar el pago")

        # Multiselect con tipo + número + saldo (con emojis)
        opciones_display = []
        for doc in todos_pendientes:
            emoji = "📄" if doc['tipo'] == "FC" else "💳"
            tipo_label = "Factura" if doc['tipo'] == "FC" else "Nota de Crédito"
            opciones_display.append(f"{emoji} [{tipo_label}] {doc['numero']} - Saldo: ${_fmt_monto(doc['saldo'])}")
        opciones_map = {display: doc for display, doc in zip(opciones_display, todos_pendientes)}

        seleccionadas_display = st.multiselect(
            "Documentos a pagar",
            opciones_display,
            key="odp_multiselect_docs"
        )

        if seleccionadas_display and monto_pago > 0:
            seleccionados = [opciones_map[d] for d in seleccionadas_display]
            fc_seleccionadas = [d for d in seleccionados if d["tipo"] == "FC"]
            nc_seleccionadas = [d for d in seleccionados if d["tipo"] == "NC"]

            if nc_seleccionadas and not fc_seleccionadas:
                st.error("Para aplicar una Nota de Crédito seleccioná también al menos una factura: la NC se aplica directamente contra la factura, no contra la orden de pago.")
            else:
                # Cascada en dos pasadas: primero se netean las NC contra
                # las facturas seleccionadas (como si fueran otro medio
                # de pago), y recién sobre lo que queda pendiente después
                # de eso se aplica el efectivo de la ODP. Antes se
                # repartía el monto de la ODP en proporción al saldo de
                # CADA documento (FC y NC por igual), lo que dejaba las
                # facturas en "Parcial" aunque el neto (FC - NC) coincidiera
                # exacto con la ODP: la NC "competía" por una porción del
                # pago en vez de descontarse primero.
                saldo_restante_fc = {fc["id"]: fc["saldo"] for fc in fc_seleccionadas}
                aplicaciones_nc = []
                for nc in nc_seleccionadas:
                    nc_restante = nc["saldo"]
                    for fc in fc_seleccionadas:
                        if nc_restante <= 0:
                            break
                        disponible = saldo_restante_fc[fc["id"]]
                        if disponible <= 0:
                            continue
                        aplicar = round(min(nc_restante, disponible), 2)
                        if aplicar > 0:
                            aplicaciones_nc.append({"fc_id": fc["id"], "fc_numero": fc["numero"], "nc_id": nc["id"], "nc_numero": nc["numero"], "monto": aplicar})
                            saldo_restante_fc[fc["id"]] -= aplicar
                            nc_restante -= aplicar

                aplicaciones_efectivo = []
                efectivo_restante = monto_pago
                for fc in fc_seleccionadas:
                    if efectivo_restante <= 0:
                        break
                    disponible = saldo_restante_fc[fc["id"]]
                    if disponible <= 0:
                        continue
                    aplicar = round(min(efectivo_restante, disponible), 2)
                    if aplicar > 0:
                        aplicaciones_efectivo.append({"fc_id": fc["id"], "fc_numero": fc["numero"], "monto": aplicar})
                        saldo_restante_fc[fc["id"]] -= aplicar
                        efectivo_restante -= aplicar

                total_nc_aplicada = sum(a["monto"] for a in aplicaciones_nc)
                total_efectivo_aplicado = sum(a["monto"] for a in aplicaciones_efectivo)

                st.write("")
                st.markdown("**Distribución automática del pago:**")

                for fc in fc_seleccionadas:
                    nc_de_esta_fc = sum(a["monto"] for a in aplicaciones_nc if a["fc_id"] == fc["id"])
                    ef_de_esta_fc = sum(a["monto"] for a in aplicaciones_efectivo if a["fc_id"] == fc["id"])
                    saldo_final = round(fc["saldo"] - nc_de_esta_fc - ef_de_esta_fc, 2)
                    col1, col2, col3, col4 = st.columns([2, 1.3, 1.6, 1.3])
                    with col1:
                        st.markdown(f'<div style="background-color: #E8F5E9; padding: 8px; border-radius: 4px; color: #2E7D32;"><b>📄 Factura</b><br/>{fc["numero"]}</div>', unsafe_allow_html=True)
                    with col2:
                        st.write(f"Saldo: ${_fmt_monto(fc['saldo'])}")
                    with col3:
                        st.write(f"NC ${_fmt_monto(nc_de_esta_fc)} + Efectivo ${_fmt_monto(ef_de_esta_fc)}")
                    with col4:
                        # Requiere que se haya aplicado algo (no solo que
                        # el saldo sea chico): una factura seleccionada
                        # pero sin nada asignado (el efectivo se agotó
                        # antes en la cascada) no debe leerse "Saldada".
                        aplicado_a_esta_fc = nc_de_esta_fc + ef_de_esta_fc
                        saldada = aplicado_a_esta_fc > 0 and saldo_final <= TOLERANCIA_SALDO
                        st.markdown("✅ **Saldada**" if saldada else f"⚠️ Queda ${_fmt_monto(saldo_final)}")

                for nc in nc_seleccionadas:
                    aplicado_de_esta_nc = sum(a["monto"] for a in aplicaciones_nc if a["nc_id"] == nc["id"])
                    col1, col2, col3 = st.columns([2, 1.3, 1.3])
                    with col1:
                        st.markdown(f'<div style="background-color: #FFF3E0; padding: 8px; border-radius: 4px; color: #E65100;"><b>💳 Nota de Crédito</b><br/>{nc["numero"]}</div>', unsafe_allow_html=True)
                    with col2:
                        st.write(f"Saldo: ${_fmt_monto(nc['saldo'])}")
                    with col3:
                        st.write(f"Aplicado: ${_fmt_monto(aplicado_de_esta_nc)}")

                st.markdown("---")
                c1, c2, c3 = st.columns(3)
                with c1:
                    st.metric("Monto de ODP", f"${_fmt_monto(monto_pago)}")
                with c2:
                    st.metric("Efectivo aplicado", f"${_fmt_monto(total_efectivo_aplicado)}")
                with c3:
                    st.metric("Sin aplicar", f"${_fmt_monto(monto_pago - total_efectivo_aplicado)}")
                if total_nc_aplicada > 0:
                    st.caption(f"Además, ${_fmt_monto(total_nc_aplicada)} cubiertos con las NC seleccionadas (no sale del monto de la ODP, se descuenta directo de las facturas).")

                if st.button("Registrar y aplicar", use_container_width=True, key="registrar_y_aplicar"):
                    if not numero_odp.strip():
                        st.error("Ingresa un número de ODP")
                    elif numero_odp.strip().lower() in numeros_odp_existentes:
                        st.error(f"⚠️ El número {numero_odp} ya fue utilizado. Elegí otro número.")
                    elif monto_pago <= 0:
                        st.error("El monto debe ser mayor a 0")
                    elif total_efectivo_aplicado == 0 and total_nc_aplicada == 0:
                        st.error("Selecciona al menos un documento para aplicar el pago")
                    else:
                        try:
                            payment_id = crear_payment(
                                payment_date=fecha_pago.isoformat(), amount=monto_pago,
                                payer=pagador, description=descripcion, created_by="Dai",
                                payment_number=numero_odp
                            )
                            for a in aplicaciones_nc:
                                crear_invoice_credit_mapping(a["fc_id"], a["nc_id"], a["monto"], payment_id=payment_id)
                            for a in aplicaciones_efectivo:
                                crear_mapping(a["fc_id"], payment_id, a["monto"])
                            st.success(f"Orden registrada: ${_fmt_monto(total_efectivo_aplicado, 2)} en efectivo + ${_fmt_monto(total_nc_aplicada, 2)} en NC aplicados.")
                            st.rerun()
                        except Exception as e:
                            st.error(str(e))
        elif not todos_pendientes:
            st.info("No hay documentos con saldo pendiente")
        else:
            st.info("Selecciona al menos un documento para ver la distribución")
    else:
        st.info("No hay facturas ni NC con saldo pendiente")

    st.markdown('</div>', unsafe_allow_html=True)


# ============================================
# TAB: BALANCE
# ============================================

def _tab_balance():
    st.markdown("""
    <div class="syna-filters">
        <h3>Filtros</h3>
    </div>
    """, unsafe_allow_html=True)

    col0, col1, col2, col3 = st.columns([1.2, 1, 1, 1])
    with col0:
        filtrar_por = st.selectbox(
            "Filtrar por", ["Fecha de comprobante", "Fecha de vencimiento"], key="balance_filtrar_por",
        )
    with col1:
        fecha_desde = st.date_input("Desde", value=None, format="DD/MM/YYYY", key="balance_desde")
    with col2:
        fecha_hasta = st.date_input("Hasta", value=None, format="DD/MM/YYYY", key="balance_hasta")
    with col3:
        estado = st.selectbox("Estado", ["Todas", "Pagadas", "Impagas", "Parciales"], key="balance_estado")
    if filtrar_por == "Fecha de vencimiento":
        st.caption("Una NC sin vencimiento cargado queda afuera de este filtro (no hay fecha contra la cual compararla).")

    balance = calcular_balance_syna()
    # Defensivo: si alguna vez el dict viniera incompleto (versión vieja de
    # syna_db.py en un proceso que no se reinició tras un deploy, por
    # ejemplo), no tumbar toda la pantalla SYNA por un KeyError.
    for _clave, _default in [
        ("total_facturado", 0), ("total_nc", 0), ("total_pagado", 0),
        ("total_ordenes_pago", 0), ("pagos_sin_aplicar", 0), ("saldo_pendiente", 0),
    ]:
        balance.setdefault(_clave, _default)
    invoices = obtener_invoices()
    credits = obtener_credits()

    # El campo de fecha sobre el que se filtra depende de "Filtrar por": la
    # fecha del comprobante (invoice_date/credit_date) o la fecha de
    # vencimiento (due_date, también disponible en NC). Una NC sin
    # vencimiento cargado queda afuera del filtro por vencimiento (no hay
    # fecha contra la cual comparar), igual que pasaría con una factura
    # sin vencimiento.
    campo_fecha_fc = "due_date" if filtrar_por == "Fecha de vencimiento" else "invoice_date"
    campo_fecha_nc = "due_date" if filtrar_por == "Fecha de vencimiento" else "credit_date"

    inv_filtradas = invoices
    if fecha_desde:
        inv_filtradas = [i for i in inv_filtradas if i.get(campo_fecha_fc) and i[campo_fecha_fc] >= fecha_desde.isoformat()]
    if fecha_hasta:
        inv_filtradas = [i for i in inv_filtradas if i.get(campo_fecha_fc) and i[campo_fecha_fc] <= fecha_hasta.isoformat()]
    if estado != "Todas":
        estado_map = {"Pagadas": "Pagada", "Impagas": "Impaga", "Parciales": "Parcialmente pagada"}
        inv_filtradas = [i for i in inv_filtradas if i["estado"] == estado_map.get(estado, "")]

    credits_filtrados = credits
    if fecha_desde:
        credits_filtrados = [c for c in credits_filtrados if c.get(campo_fecha_nc) and c[campo_fecha_nc] >= fecha_desde.isoformat()]
    if fecha_hasta:
        credits_filtrados = [c for c in credits_filtrados if c.get(campo_fecha_nc) and c[campo_fecha_nc] <= fecha_hasta.isoformat()]

    hay_filtro_activo = bool(fecha_desde or fecha_hasta or estado != "Todas")

    # Las tarjetas de resumen reflejan lo que está filtrado, no el total
    # general: si hay un filtro activo, se recalculan sobre inv_filtradas
    # en vez de usar el balance global.
    total_facturado_view = sum(i["amount"] for i in inv_filtradas)
    # "FC sin abonar" usa el saldo YA neteado de cada factura (que
    # calcular_saldo_factura ya calcula restando efectivo Y NC aplicada
    # una sola vez cada uno) - sumarlo acá no vuelve a tocar la NC para
    # nada, así que no hay forma de que quede descontada dos veces. La
    # tarjeta anterior fusionaba "efectivo + NC aplicada" en un número
    # que no se podía verificar a simple vista contra el total de las
    # órdenes de pago; esta versión evita esa mezcla.
    total_fc_pendiente_view = sum(max(i["saldo"], 0) for i in inv_filtradas)
    total_nc_disponible_view = sum(c["saldo"] for c in credits_filtrados)
    saldo_view = total_fc_pendiente_view - total_nc_disponible_view

    st.markdown("#### Estado general de cuenta")
    if hay_filtro_activo:
        st.caption("Mostrando el resultado con los filtros aplicados arriba.")

    # Tarjeta única y destacada: el número que importa (lo que SYNA debe
    # pagar realmente, ya con NC y pagos aplicados descontados). Todo lo
    # demás es el detalle de cómo se compone ese número.
    color_class = "negative" if saldo_view > 0 else "positive"
    st.markdown(f"""<div class="syna-card syna-card-total">
        <div class="syna-card-label">Pendiente a abonar por SYNA (FC sin abonar − NC disponibles)</div>
        <div class="syna-card-value-big {color_class}">${_fmt_monto(saldo_view)}</div>
    </div>""", unsafe_allow_html=True)

    st.caption("Detalle de cómo se compone ese número:")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(f"""<div class="syna-card">
            <div class="syna-card-label">Total facturado (bruto)</div>
            <div class="syna-card-value neutral">${_fmt_monto(total_facturado_view)}</div>
        </div>""", unsafe_allow_html=True)
    with col2:
        st.markdown(f"""<div class="syna-card">
            <div class="syna-card-label">FC sin abonar (saldo pendiente)</div>
            <div class="syna-card-value positive">${_fmt_monto(total_fc_pendiente_view)}</div>
        </div>""", unsafe_allow_html=True)
    with col3:
        st.markdown(f"""<div class="syna-card">
            <div class="syna-card-label">NC disponible (sin aplicar todavía)</div>
            <div class="syna-card-value neutral">${_fmt_monto(total_nc_disponible_view)}</div>
        </div>""", unsafe_allow_html=True)
    if balance["pagos_sin_aplicar"] > 0:
        st.markdown(f'<div class="syna-alert">Hay ${_fmt_monto(balance["pagos_sin_aplicar"], 2)} en órdenes de pago registradas que todavía no fueron aplicadas a ninguna factura (no impactan el saldo hasta aplicarlas en la pestaña Comprobantes).</div>', unsafe_allow_html=True)

    # Vista de triage en vez de un libro contable cronológico: separa lo
    # que necesita atención (saldo pendiente) de lo que ya está resuelto,
    # en vez de un listado de movimientos con saldo acumulado corrido -
    # ese acumulado, con miles de comprobantes reales, da un número
    # gigante sin relación directa con "cuánto falta cobrar hoy", y las
    # etiquetas tipo "002-0429 → 005-03715" no se entienden de un vistazo.
    st.markdown("---")
    st.markdown("#### Estado de facturas y notas de crédito")

    pendientes_fc = [i for i in inv_filtradas if i["estado"] != "Pagada"]
    resueltas_fc = [i for i in inv_filtradas if i["estado"] == "Pagada"]
    # Igual que en determinar_estado_factura: la tolerancia solo cuenta
    # como resuelto si algo se aplicó de verdad (amount - saldo > 0), no
    # por el solo hecho de que el monto total sea chico.
    pendientes_nc = [c for c in credits_filtrados if c["saldo"] > TOLERANCIA_SALDO or c["saldo"] >= c["amount"]]
    resueltas_nc = [c for c in credits_filtrados if c["saldo"] <= TOLERANCIA_SALDO and c["saldo"] < c["amount"]]

    total_pendientes = len(pendientes_fc) + len(pendientes_nc)
    total_resueltas = len(resueltas_fc) + len(resueltas_nc)

    def _fila_fc(inv):
        return {
            "Comprobante": inv["invoice_number"], "Tipo": "Factura",
            "Mes facturación": _fmt_mes_facturacion(inv.get("billing_month")),
            "Categoría": inv.get("category") or "—",
            "Monto": f"$ {_fmt_monto(inv['amount'], 2)}",
            "Fecha comprobante": _fmt_fecha(inv.get("invoice_date")),
            "Fecha vencimiento": _fmt_fecha(inv.get("due_date")) if inv.get("due_date") else "—",
            "_venc_sort": inv.get("due_date") or "9999-99-99",
            "Estado": inv["estado"] if inv["estado"] != "Parcialmente pagada" else "Parcial",
        }

    def _fila_nc(cr, pendiente):
        return {
            "Comprobante": cr["credit_number"], "Tipo": "Nota de Crédito",
            "Mes facturación": _fmt_mes_facturacion(cr.get("billing_month")),
            "Categoría": cr.get("category") or "—",
            "Monto": f"$ {_fmt_monto(cr['amount'], 2)}",
            "Fecha comprobante": _fmt_fecha(cr.get("credit_date")),
            "Fecha vencimiento": _fmt_fecha(cr.get("due_date")) if cr.get("due_date") else "—",
            "_venc_sort": cr.get("due_date") or "9999-99-99",
            "Estado": ("Disponible" if cr["saldo"] >= cr["amount"] - 0.01 else "Parcial") if pendiente else "Aplicada",
        }

    def _colorear_estado_triage(row):
        estilos = [""] * len(row)
        idx = row.index.get_loc("Estado")
        estado = row["Estado"]
        if estado in ("Pagada", "Aplicada"):
            estilos[idx] = "background-color: #F0FDF4; color: #15803D; font-weight: 600;"
        elif estado in ("Impaga", "Disponible"):
            estilos[idx] = "background-color: #FEF2F2; color: #B91C1C; font-weight: 600;"
        else:
            estilos[idx] = "background-color: #FFFBEB; color: #B45309; font-weight: 600;"
        return estilos

    st.markdown(f"##### ⚠️ Requieren atención ({total_pendientes})")
    if total_pendientes:
        filas_pend = [_fila_fc(i) for i in pendientes_fc] + [_fila_nc(c, True) for c in pendientes_nc]
        df_pend = pd.DataFrame(filas_pend).sort_values("_venc_sort", ascending=True).drop(columns="_venc_sort")
        st.dataframe(
            df_pend.style.apply(_colorear_estado_triage, axis=1),
            column_config={
                "Monto": st.column_config.TextColumn("Monto"),
            },
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.success("No hay facturas ni NC pendientes en este período. Todo al día.")

    with st.expander(f"✅ Ya están OK ({total_resueltas})"):
        if total_resueltas:
            filas_ok = [_fila_fc(i) for i in resueltas_fc] + [_fila_nc(c, False) for c in resueltas_nc]
            df_ok = pd.DataFrame(filas_ok).sort_values("_venc_sort", ascending=True).drop(columns="_venc_sort")
            st.dataframe(
                df_ok.style.apply(_colorear_estado_triage, axis=1),
                column_config={
                    "Monto": st.column_config.TextColumn("Monto"),
                },
                hide_index=True,
                use_container_width=True,
            )
        else:
            st.caption("Todavía no hay nada resuelto en este período.")

    st.markdown("---")
    st.markdown("#### Próximos vencimientos (30 días)")

    vencimientos = obtener_proximos_vencimientos(30)
    if vencimientos:
        for v in vencimientos[:5]:
            st.markdown(f"""
            <div class="syna-card" style="margin-bottom:8px;">
                <strong style="color:#B91C1C;">{v['invoice_number']}</strong>
                <span style="color:var(--text-body);"> · vence {_fmt_fecha(v['due_date'])} · saldo ${_fmt_monto(v['saldo'], 2)}</span>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.success("Sin vencimientos próximos.")


# ============================================
# TAB: HISTÓRICO
# ============================================

def _mes_texto_a_codigo(texto):
    """Convierte 'Abril 2026' a '2026-04' (inverso de _fmt_mes_facturacion).
    Usado solo por la restauración desde CSV."""
    if not texto or texto == "—":
        return ""
    try:
        nombre, anio = texto.rsplit(" ", 1)
        idx = _MESES.index(nombre) + 1
        return f"{anio}-{idx:02d}"
    except (ValueError, IndexError):
        return ""


def _tab_restaurar_backup():
    """Herramienta de uso único para restaurar comprobantes base (número,
    monto, fecha, mes de facturación, categoría) desde un CSV exportado de
    'Todos los comprobantes', después de una pérdida de datos. No
    reconstruye aplicaciones NC/ODP-a-factura (ese CSV no las incluye):
    esas relaciones hay que volver a cargarlas a mano desde la pestaña
    Comprobantes una vez restaurados los comprobantes base."""
    with st.expander("🔧 Restaurar comprobantes desde backup CSV (recuperación de datos)"):
        st.warning("Usar solo para recuperar comprobantes perdidos. Esto NO restaura qué NC o efectivo se aplicó a qué factura — eso hay que volver a cargarlo manualmente en la pestaña Comprobantes después.")
        archivo = st.file_uploader("CSV exportado ('Todos los comprobantes')", type=["csv"], key="restaurar_csv")
        if archivo is None:
            return

        try:
            df = pd.read_csv(archivo, encoding="utf-8-sig")
        except Exception as e:
            st.error(f"No se pudo leer el CSV: {e}")
            return

        columnas_esperadas = {"Comprobante", "Tipo", "Mes facturación", "Categoría", "Monto", "Fecha"}
        if not columnas_esperadas.issubset(set(df.columns)):
            st.error(f"El CSV no tiene las columnas esperadas: {columnas_esperadas}")
            return

        st.markdown(f"**Vista previa ({len(df)} filas):**")
        st.dataframe(df, hide_index=True, use_container_width=True)

        if st.button("Confirmar restauración", key="confirmar_restauracion_csv"):
            invoices_existentes = {i["invoice_number"].strip().lower() for i in obtener_invoices()}
            credits_existentes = {c["credit_number"].strip().lower() for c in obtener_credits()}
            payments_existentes = {
                p["payment_number"].strip().lower() for p in obtener_payments() if p.get("payment_number")
            }

            resultados = []
            for _, fila in df.iterrows():
                numero = str(fila["Comprobante"]).strip()
                tipo = str(fila["Tipo"]).strip()
                monto = float(fila["Monto"])
                fecha = str(fila["Fecha"]).strip()
                billing_month = _mes_texto_a_codigo(str(fila.get("Mes facturación", "")))
                categoria = str(fila.get("Categoría", "")).strip()
                if categoria == "—":
                    categoria = ""

                try:
                    if tipo == "Factura":
                        if numero.strip().lower() in invoices_existentes:
                            resultados.append((numero, "omitida (ya existe)"))
                            continue
                        crear_invoice(
                            invoice_number=numero, amount=monto, invoice_date=fecha, due_date="",
                            notes="Restaurado desde backup CSV; falta cargar vencimiento",
                            created_by="Dai", billing_month=billing_month, category=categoria
                        )
                        resultados.append((numero, "restaurada"))
                    elif tipo == "Nota de Crédito":
                        if numero.strip().lower() in credits_existentes:
                            resultados.append((numero, "omitida (ya existe)"))
                            continue
                        crear_credit(
                            credit_number=numero, amount=monto, credit_date=fecha, used=False,
                            created_by="Dai", billing_month=billing_month, category=categoria
                        )
                        resultados.append((numero, "restaurada"))
                    elif tipo == "Orden de Pago":
                        if numero.strip().lower() in payments_existentes:
                            resultados.append((numero, "omitida (ya existe)"))
                            continue
                        crear_payment(
                            payment_date=fecha, amount=monto, payer="", description="Restaurado desde backup CSV",
                            created_by="Dai", payment_number=numero
                        )
                        resultados.append((numero, "restaurada"))
                    else:
                        resultados.append((numero, f"tipo desconocido: {tipo}"))
                except Exception as e:
                    resultados.append((numero, f"ERROR: {e}"))

            st.markdown("**Resultado:**")
            st.dataframe(pd.DataFrame(resultados, columns=["Comprobante", "Resultado"]), hide_index=True, use_container_width=True)
            st.success("Restauración terminada. Revisá la pestaña Comprobantes y volvé a aplicar manualmente las NC/pagos a cada factura.")


def _tab_historico():
    _tab_restaurar_backup()

    st.markdown("#### Registro de auditoría")

    logs = obtener_audit_log()
    if not logs:
        st.info("Sin registros de auditoría.")
        return

    html = '<table class="syna-table"><thead><tr><th>Fecha/Hora</th><th>Usuario</th><th>Acción</th></tr></thead><tbody>'
    for log in logs[:50]:
        html += f'<tr><td>{_fmt_fecha_hora(log["timestamp"])}</td><td>{log["user"]}</td>'
        html += f'<td>{log["action"].replace("_", " ").title()}</td></tr>'
    html += '</tbody></table>'
    st.markdown(html, unsafe_allow_html=True)
