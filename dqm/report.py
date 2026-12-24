"""Static, self-contained Before & After report."""
from html import escape
from pathlib import Path

LABELS = {
    "duplicate_record": "Registros duplicados", "null_value": "Valores nulos", "invalid_type": "Tipos inválidos",
    "orphan_fk": "Claves huérfanas", "invalid_date": "Fechas inválidas", "incorrect_price": "Precios incorrectos",
    "invalid_quantity": "Cantidades inválidas", "inconsistent_category": "Categorías inconsistentes",
    "unexpected_value": "Valores inesperados", "missing_record": "Registros faltantes",
    "schema_change": "Cambios de esquema"}

CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#191919;--muted:#666;--line:#e4e4e4;--s1:#257de0;--s2:#f47230;--s3:#00b894}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--fg:#efefef;--muted:#9c9c9c;--line:#333;--s1:#338ced;--s2:#e76624;--s3:#00a888}}
body{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;max-width:920px;margin:0 auto;padding:24px}
h2{margin-top:40px}.note{color:var(--muted)}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:right}th:first-child,td:first-child{text-align:left}
.scroll{overflow-x:auto}
.legend span{margin-right:16px}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px}
.group{display:grid;grid-template-columns:200px 1fr;gap:8px;margin:12px 0;align-items:center}
.bar{display:flex;align-items:center;gap:8px;margin-bottom:2px}.bar b{height:12px;border-radius:0 4px 4px 0;min-width:1px}
.bar small{color:var(--muted);white-space:nowrap}
@media (max-width:600px){.group{grid-template-columns:1fr}}
"""


def money(v):
    return f"${v:,.0f}"


def pct(v):
    return "—" if v is None else f"{v:.1%}"


def gap(value, truth):
    return "—" if not truth else f"{(value - truth) / truth:+.1%}"


def table(head, rows):
    th = "".join(f"<th>{escape(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def bars(groups, series, scale, fmt):
    """groups: [(label, [value per series])]"""
    legend = "".join(f'<span><i style="background:var(--s{c})"></i>{escape(n)}</span>' for n, c in series)
    out = [f'<p class="legend">{legend}</p>']
    for label, values in groups:
        marks = ""
        for (name, color), v in zip(series, values):
            width = 0 if v is None or not scale else max(min(v / scale, 1), 0) * 75
            tip = escape(f"{label} · {name}: {fmt(v)}")
            marks += (f'<div class="bar" title="{tip}"><b style="width:{width:.2f}%;background:var(--s{color})"></b>'
                      f"<small>{fmt(v)}</small></div>")
        out.append(f'<div class="group"><span>{escape(label)}</span><div>{marks}</div></div>')
    return "".join(out)


def render(path: Path, scenarios: dict, metrics: dict, context: dict) -> None:
    clean, before, after = scenarios["clean"], scenarios["before"], scenarios["after"]
    kpi_rows = []
    for key, label, fmt in (("sales", "Ventas", money), ("lines", "Líneas de venta", "{:,}".format),
                            ("baskets", "Tickets", "{:,}".format), ("households", "Hogares", "{:,}".format),
                            ("avg_basket", "Ticket medio", "${:,.2f}".format)):
        kpi_rows.append([label, fmt(before[key]), gap(before[key], clean[key]), fmt(after[key]),
                         gap(after[key], clean[key]), fmt(clean[key])])
    kpi_rows.append(["Departamentos distintos", len(before["departments"]), "", len(after["departments"]), "",
                     len(clean["departments"])])

    top = sorted(clean["departments"], key=clean["departments"].get, reverse=True)[:8]
    series = [("Before (sin controles)", 2), ("After (validado)", 1), ("Clean (referencia)", 3)]
    groups = [(d, [s["departments"].get(d, 0) for s in (before, after, clean)]) for d in top]
    # the scale follows the reference, so an inflated Before is clipped and keeps its printed value
    scale = 1.25 * max((clean["departments"][d] for d in top), default=1)

    by_type = metrics["by_type"]
    quality = bars([(LABELS[k], [m["precision"], m["recall"]]) for k, m in by_type.items()],
                   [("Precision", 1), ("Recall", 2)], 1.0, pct)
    detail = [[LABELS[k], m["tp"], m["fp"], m["fn"], pct(m["precision"]), pct(m["recall"]), pct(m["f1"])]
              for k, m in by_type.items()]
    for name, key in (("Total (con tipo correcto)", "overall"), ("Filas afectadas (cualquier tipo)", "row_detection")):
        m = metrics[key]
        detail.append([name, m["tp"], m["fp"], m["fn"], pct(m["precision"]), pct(m["recall"]), pct(m["f1"])])

    html = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Data Quality: Before &amp; After</title><style>{CSS}</style></head><body>
<h1>Calidad de datos: Before &amp; After</h1>
<p class="note">Datos sintéticos generados a partir de estadísticas agregadas. No son resultados de un negocio real.
Semilla {context['seed']}, {context['households']:,} hogares, {context['anomalies']:,} anomalías inyectadas.</p>

<h2>Impacto en el negocio</h2>
<p><b>Before</b> calcula sobre los datos sucios sin controles. <b>After</b> calcula sobre lo que aprueba el motor.
<b>Clean</b> es la verdad de referencia. El porcentaje es la diferencia contra Clean.</p>
{table(["KPI", "Before", "Δ", "After", "Δ", "Clean"], kpi_rows)}
<p class="note">Poner filas en cuarentena evita cifras falsas, pero también deja ventas fuera: After no recupera lo que
no puede reparar.</p>

<h2>Ventas por departamento (8 principales)</h2>
{bars(groups, series, scale, lambda v: money(v))}
<p class="note">Las barras se recortan en 1,25 veces el mayor valor de referencia; la cifra muestra el valor real.</p>

<h2>Qué tan bien detecta el motor</h2>
<p>Comparación contra el ground truth. Falso positivo: hallazgo sin anomalía inyectada. Falso negativo: anomalía
no detectada. Sobre el dataset Clean el motor produce <b>{context['clean_findings']:,}</b> hallazgos.</p>
{quality}
<h3>Detalle</h3>
{table(["Anomalía", "TP", "FP", "FN", "Precision", "Recall", "F1"], detail)}
<p class="note">Unidad de medida: fila y tipo; (tabla, columna) en cambios de esquema; (tabla, día o semana y tienda)
en registros faltantes. Una fila eliminada no se puede identificar, solo el total de control que ya no cuadra.</p>

<h2>Límites de esta evaluación</h2>
<ul>
<li>El mismo proyecto escribe el inyector y el motor, así que estas cifras son un techo y no predicen el desempeño
con errores reales.</li>
<li>Los errores sutiles (un precio 1,4 veces mayor o una cantidad 4 veces mayor) suelen quedar dentro de los umbrales.</li>
<li>La detección de faltantes depende de que el sistema de origen entregue totales de control.</li>
</ul>
</body></html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
