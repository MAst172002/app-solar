# ☀️ Viabilidad Solar Residencial (Cali)

App interna para evaluar la viabilidad técnica y financiera de sistemas solares residenciales en dos modelos de negocio: PPA y cuota fija.

## Estado
- ✅ **Fase 1:** menú lateral, página de proyecto y supuestos, matriz de consumo de 7 días × 24 horas, y opción para guardar y abrir proyectos.
- ✅ **Fase 2:** radiación solar (PVGIS / NASA POWER a partir de la dirección) y ventana de equipos con CAPEX.
- ✅ **Fase 3:** simulación de generación (pvlib), tablas 7×24 de generación/consumo/autoconsumo/excedentes/importación, liquidación CREG 174 y análisis de sobredimensionamiento.
- ✅ **Fase 4:** perspectiva del cliente: red vs. PPA vs. cuota fija, amortización, opción de compra y tarifa PPA de equilibrio.
- ✅ **Fase 5:** perspectiva de la empresa: flujo de caja, VPN, TIR (proyecto e inversionista), payback, LCOE, DSCR, Ley 1715, sensibilidad, escenarios y tarifas mínimas.
- 🚧 **Fase 6:** resumen ejecutivo y exportación a Excel/PDF.

## Enlace
https://viabilidad-solar-cali.streamlit.app

## Correrla en tu computador (opcional)
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Estructura
- `app.py`: menú lateral y opciones de guardar y abrir proyectos.
- `core/`: cálculos (consumo, tarifas y formato), separados de las pantallas.
- `paginas/`: una pantalla por cada ventana de la app.
