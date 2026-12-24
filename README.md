# data-quality-monitoring

Mide qué tan bien un motor de validación detecta errores de datos. Genera un dataset sintético de retail en dos
versiones (limpia y con anomalías conocidas), lo procesa en capas Bronze, Silver y Gold, y produce un reporte
Before & After con precision, recall, falsos positivos y falsos negativos.

## Ejecutar

Requiere Python 3.11 o superior y una copia propia de *dunnhumby – The Complete Journey* como referencia.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
$env:DQM_SOURCE_DIR = "C:\ruta\a\dunnhumby_complete_journey"   # o edita config\pipeline.toml
.venv\Scripts\python -m dqm profile    # una vez: aprende estadísticas agregadas
.venv\Scripts\python -m dqm run        # genera, inyecta, valida, evalúa y escribe el reporte
.venv\Scripts\python -m pytest         # no necesita dunnhumby
```

El reporte queda en `reports/before_after.html`.

Los porcentajes de anomalías están en `config/pipeline.toml` y se pueden cambiar al ejecutar:

```powershell
.venv\Scripts\python -m dqm run --rate null_value=0.05 --rate orphan_fk=0
```

Los porcentajes son sobre filas elegibles de cada tabla. En `schema_change` es sobre el número de tablas.

## Flujo

```
dunnhumby (solo lectura) -> perfil agregado -> Clean -> inyector -> Dirty + ground_truth.csv
Dirty -> Bronze (texto, tal cual) -> reglas -> Silver + cuarentena -> Gold (KPIs)
hallazgos del motor  <->  ground_truth.csv  ->  precision / recall
```

| Módulo | Contenido |
|---|---|
| `dqm/schema.py` | Contrato de datos: columnas, tipos, claves, referencias |
| `dqm/profile.py` | Estadísticas agregadas del dataset de referencia |
| `dqm/generate.py` | Dataset Clean, dominios válidos y totales de control |
| `dqm/inject.py` | Dataset Dirty y ground truth |
| `dqm/engine.py` | Bronze, reglas, Silver y cuarentena. No lee el ground truth |
| `dqm/gold.py`, `evaluate.py`, `report.py` | KPIs, métricas y reporte HTML |

## Qué se detecta y cómo

| Anomalía | Regla | Tratamiento en Silver |
|---|---|---|
| Duplicados | Fila idéntica con clave completa | Se elimina la copia |
| Nulos, tipos inválidos, claves huérfanas | Contrato | Hechos: cuarentena. Dimensiones: se vacía la celda |
| Fechas inválidas | Rango del calendario, `DAY` contra `WEEK_NO` | Igual que arriba |
| Precios | Precio unitario contra la mediana del producto | Cuarentena |
| Cantidades | Negativas, cero con cobro, muy por encima de lo habitual | Cuarentena |
| Categorías inconsistentes | Coincide con el dominio al ignorar mayúsculas y puntuación | Se corrige |
| Valores inesperados | Fuera del dominio | Cuarentena o celda vacía |
| Registros faltantes | Filas por debajo del total de control | Solo se reporta |
| Cambios de esquema | Cabecera contra el contrato, con recuperación de renombres | Se reporta y se mapea |

## Límites

- El inyector y el motor son del mismo proyecto: las métricas son un techo, no predicen el desempeño real.
- Varios errores sutiles quedan dentro de los umbrales.
- Un error de cantidad pequeño puede reportarse como error de precio.
- La detección de faltantes depende de totales de control entregados por el sistema de origen.

## Datos

El dataset de referencia solo se lee. El perfil, los datasets, las capas y los reportes se derivan de él, se
guardan en `data/` y `reports/`, y **no se publican**. Este proyecto no está afiliado a dunnhumby.
