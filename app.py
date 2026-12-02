"""Punto de entrada de la app. Ejecutar con:  streamlit run app.py"""

import streamlit as st

from core import estado

st.set_page_config(page_title="Viabilidad Solar Residencial", page_icon="☀️", layout="wide")
estado.iniciar()

paginas = {
    "Proyecto": [
        st.Page("paginas/proyecto.py", title="1. Proyecto y supuestos", icon="📋", default=True),
        st.Page("paginas/consumo.py", title="2. Matriz de consumo", icon="🏠"),
    ],
    "Técnico": [
        st.Page("paginas/radiacion.py", title="3. Radiación solar", icon="☀️"),
        st.Page("paginas/equipos.py", title="4. Equipos", icon="🔧"),
        st.Page("paginas/generacion.py", title="5. Generación y balance", icon="⚡"),
    ],
    "Financiero": [
        st.Page("paginas/fin_cliente.py", title="6. Perspectiva cliente", icon="👤"),
        st.Page("paginas/fin_empresa.py", title="7. Perspectiva empresa", icon="🏢"),
        st.Page("paginas/resumen.py", title="8. Resumen y exportar", icon="📊"),
    ],
}
navegacion = st.navigation(paginas)

# ---- Guardar / cargar proyecto (siempre visible en el menú lateral) ----
with st.sidebar:
    st.caption("💾 Proyecto")
    nombre = st.session_state.datos.get("cliente") or "proyecto"
    st.download_button(
        "Guardar proyecto",
        data=estado.exportar_json(),
        file_name=f"solar_{nombre.replace(' ', '_')}.json",
        mime="application/json",
        width="stretch",
    )
    archivo = st.file_uploader("Abrir proyecto guardado", type="json")
    if archivo is not None and st.session_state.get("ultimo_archivo") != archivo.file_id:
        try:
            estado.importar_json(archivo.getvalue().decode("utf-8"))
            st.session_state.ultimo_archivo = archivo.file_id
            st.success("Proyecto cargado.")
            st.rerun()
        except Exception as e:  # archivo dañado o de otra app
            st.error(f"No se pudo abrir el archivo: {e}")
    if st.button("Nuevo proyecto", width="stretch"):
        for k in ["datos", "matriz_base", "cargas", "radiacion"]:
            st.session_state.pop(k, None)
        estado.limpiar_widgets()
        st.rerun()

navegacion.run()
