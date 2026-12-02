# ☀️ Viabilidad Solar Residencial (Cali)

App interna para evaluar la viabilidad técnica y financiera de sistemas solares residenciales en dos modelos de negocio: PPA y cuota fija.

## Estado
- ✅ **Fase 1:** menú lateral, página de proyecto y supuestos, matriz de consumo de 7 días × 24 horas, y opción para guardar y abrir proyectos.
- ✅ **Fase 2:** radiación solar (PVGIS / NASA POWER a partir de la dirección) y ventana de equipos con CAPEX.
- 🚧 **Fases 3 a 6:** generación, financiero y exportación.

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
