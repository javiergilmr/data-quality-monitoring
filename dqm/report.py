"""Static, self-contained Before & After report, in English and Spanish."""
from html import escape
from pathlib import Path

TEXT = {
    "en": {
        "labels": {
            "duplicate_record": "Duplicate records", "null_value": "Null values", "invalid_type": "Invalid types",
            "orphan_fk": "Orphan foreign keys", "invalid_date": "Invalid dates", "incorrect_price": "Incorrect prices",
            "invalid_quantity": "Invalid quantities", "inconsistent_category": "Inconsistent categories",
            "unexpected_value": "Unexpected values", "missing_record": "Missing records",
            "schema_change": "Schema changes"},
        "title": "Data quality: Before &amp; After",
        "intro": "Synthetic data generated from aggregate statistics. These are not the results of a real business. "
                 "Seed {seed}, {households:,} households, {anomalies:,} injected anomalies.",
        "impact": "Business impact",
        "scenarios": "<b>Before</b> is computed on the dirty data with no controls. <b>After</b> is computed on what "
                     "the engine approves. <b>Clean</b> is the reference truth. Percentages are the difference from Clean.",
        "kpis": {"sales": "Sales", "lines": "Sales lines", "baskets": "Baskets", "households": "Households",
                 "avg_basket": "Average basket", "departments": "Distinct departments"},
        "quarantine": "Quarantining rows avoids false figures, but it also leaves sales out: After does not recover "
                      "what it cannot repair.",
        "by_department": "Sales by department (top 8)",
        "series": ["Before (no controls)", "After (validated)", "Clean (reference)"],
        "clipped": "Bars are clipped at 1.25 times the largest reference value; the figure shows the actual value.",
        "detection": "How well the engine detects",
        "compared": "Compared against the ground truth. False positive: a finding with no injected anomaly. False "
                    "negative: an anomaly that was not detected. On the Clean dataset the engine raises "
                    "<b>{clean_findings:,}</b> findings.",
        "detail": "Detail", "anomaly": "Anomaly",
        "glossary_title": "How to read these columns",
        "glossary": [
            ("TP (true positive)", "There was an error and the engine detected it. For example, a price multiplied by "
             "100 that was flagged."),
            ("FP (false positive)", "The engine flagged something that was not that error: a false alarm. It includes "
             "rows with a different error, such as a wrong quantity reported as a wrong price."),
            ("FN (false negative)", "There was an error and the engine missed it. For example, a price 1.4 times "
             "higher that passed as normal."),
            ("Precision = TP / (TP + FP)", "Of everything the engine flagged, how much was right."),
            ("Recall = TP / (TP + FN)", "Of all the errors there were, how many it found."),
            ("F1", "Precision and recall in one number. It is high only when both are.")],
        "overall": "Total (with the right type)", "row_detection": "Affected rows (any type)",
        "unit": "Unit of measure: row and type; (table, column) for schema changes; (table, day or week and store) "
                "for missing records. A deleted row cannot be identified, only the control total that no longer matches.",
        "limits": "Limits of this evaluation",
        "limit_items": [
            "The injector and the engine are written by the same project, so these figures are a ceiling and do not "
            "predict performance on real errors.",
            "Subtle errors (a price 1.4 times higher or a quantity 4 times higher) usually stay within the thresholds.",
            "Detecting missing records depends on the source system delivering control totals."],
    },
    "es": {
        "labels": {
            "duplicate_record": "Registros duplicados", "null_value": "Valores nulos", "invalid_type": "Tipos inválidos",
            "orphan_fk": "Claves huérfanas", "invalid_date": "Fechas inválidas", "incorrect_price": "Precios incorrectos",
            "invalid_quantity": "Cantidades inválidas", "inconsistent_category": "Categorías inconsistentes",
            "unexpected_value": "Valores inesperados", "missing_record": "Registros faltantes",
            "schema_change": "Cambios de esquema"},
        "title": "Calidad de datos: Before &amp; After",
        "intro": "Datos sintéticos generados a partir de estadísticas agregadas. No son resultados de un negocio real. "
                 "Semilla {seed}, {households:,} hogares, {anomalies:,} anomalías inyectadas.",
        "impact": "Impacto en el negocio",
        "scenarios": "<b>Before</b> calcula sobre los datos sucios sin controles. <b>After</b> calcula sobre lo que "
                     "aprueba el motor. <b>Clean</b> es la verdad de referencia. El porcentaje es la diferencia contra Clean.",
        "kpis": {"sales": "Ventas", "lines": "Líneas de venta", "baskets": "Tickets", "households": "Hogares",
                 "avg_basket": "Ticket medio", "departments": "Departamentos distintos"},
        "quarantine": "Poner filas en cuarentena evita cifras falsas, pero también deja ventas fuera: After no "
                      "recupera lo que no puede reparar.",
        "by_department": "Ventas por departamento (8 principales)",
        "series": ["Before (sin controles)", "After (validado)", "Clean (referencia)"],
        "clipped": "Las barras se recortan en 1,25 veces el mayor valor de referencia; la cifra muestra el valor real.",
        "detection": "Qué tan bien detecta el motor",
        "compared": "Comparación contra el ground truth. Falso positivo: hallazgo sin anomalía inyectada. Falso "
                    "negativo: anomalía no detectada. Sobre el dataset Clean el motor produce "
                    "<b>{clean_findings:,}</b> hallazgos.",
        "detail": "Detalle", "anomaly": "Anomalía",
        "glossary_title": "Cómo leer estas columnas",
        "glossary": [
            ("TP (verdadero positivo)", "Había un error y el motor lo detectó. Por ejemplo, un precio multiplicado "
             "por 100 que quedó marcado."),
            ("FP (falso positivo)", "El motor marcó algo que no era ese error: una falsa alarma. Incluye filas con "
             "otro error, como una cantidad mala reportada como precio malo."),
            ("FN (falso negativo)", "Había un error y el motor no lo vio. Por ejemplo, un precio 1,4 veces mayor que "
             "pasó como normal."),
            ("Precision = TP / (TP + FP)", "De todo lo que el motor marcó, cuánto era cierto."),
            ("Recall = TP / (TP + FN)", "De todos los errores que había, cuántos encontró."),
            ("F1", "Precision y recall en un solo número. Solo es alto si ambos lo son.")],
        "overall": "Total (con tipo correcto)", "row_detection": "Filas afectadas (cualquier tipo)",
        "unit": "Unidad de medida: fila y tipo; (tabla, columna) en cambios de esquema; (tabla, día o semana y tienda) "
                "en registros faltantes. Una fila eliminada no se puede identificar, solo el total de control que ya no cuadra.",
        "limits": "Límites de esta evaluación",
        "limit_items": [
            "El mismo proyecto escribe el inyector y el motor, así que estas cifras son un techo y no predicen el "
            "desempeño con errores reales.",
            "Los errores sutiles (un precio 1,4 veces mayor o una cantidad 4 veces mayor) suelen quedar dentro de los umbrales.",
            "La detección de faltantes depende de que el sistema de origen entregue totales de control."],
    },
}

CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#191919;--muted:#666;--line:#e4e4e4;--s1:#257de0;--s2:#f47230;--s3:#00b894}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--fg:#efefef;--muted:#9c9c9c;--line:#333;--s1:#338ced;--s2:#e76624;--s3:#00a888}}
body{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;max-width:920px;margin:0 auto;padding:24px}
h2{margin-top:40px}.note{color:var(--muted)}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:right}th:first-child,td:first-child{text-align:left}
.scroll{overflow-x:auto}
dt{font-weight:600}dd{margin:0 0 8px;color:var(--muted)}
.legend span{margin-right:16px}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px}
.group{display:grid;grid-template-columns:200px 1fr;gap:8px;margin:12px 0;align-items:center}
.bar{display:flex;align-items:center;gap:8px;margin-bottom:2px}.bar b{height:12px;border-radius:0 4px 4px 0;min-width:1px}
.bar small{color:var(--muted);white-space:nowrap}
.switch{float:right}.switch button{font:inherit;background:none;color:var(--muted);border:1px solid var(--line);padding:2px 10px;cursor:pointer}
.switch button[aria-pressed=true]{color:var(--fg);border-color:var(--s1)}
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


def section(lang, scenarios, metrics, context):
    t = TEXT[lang]
    clean, before, after = scenarios["clean"], scenarios["before"], scenarios["after"]
    formats = {"sales": money, "lines": "{:,}".format, "baskets": "{:,}".format, "households": "{:,}".format,
               "avg_basket": "${:,.2f}".format}
    kpi_rows = [[t["kpis"][key], fmt(before[key]), gap(before[key], clean[key]), fmt(after[key]),
                 gap(after[key], clean[key]), fmt(clean[key])] for key, fmt in formats.items()]
    kpi_rows.append([t["kpis"]["departments"], len(before["departments"]), "", len(after["departments"]), "",
                     len(clean["departments"])])

    top = sorted(clean["departments"], key=clean["departments"].get, reverse=True)[:8]
    series = list(zip(t["series"], (2, 1, 3)))
    groups = [(d, [s["departments"].get(d, 0) for s in (before, after, clean)]) for d in top]
    # the scale follows the reference, so an inflated Before is clipped and keeps its printed value
    scale = 1.25 * max((clean["departments"][d] for d in top), default=1)

    by_type = metrics["by_type"]
    quality = bars([(t["labels"][k], [m["precision"], m["recall"]]) for k, m in by_type.items()],
                   [("Precision", 1), ("Recall", 2)], 1.0, pct)
    named = [(t["labels"][k], m) for k, m in by_type.items()]
    named += [(t[key], metrics[key]) for key in ("overall", "row_detection")]
    detail = [[name, m["tp"], m["fp"], m["fn"], pct(m["precision"]), pct(m["recall"]), pct(m["f1"])]
              for name, m in named]
    glossary = "".join(f"<dt>{term}</dt><dd>{meaning}</dd>" for term, meaning in t["glossary"])
    limits = "".join(f"<li>{item}</li>" for item in t["limit_items"])
    hidden = "" if lang == "en" else " hidden"

    return f"""<main lang="{lang}"{hidden}>
<h1>{t['title']}</h1>
<p class="note">{t['intro'].format(**context)}</p>

<h2>{t['impact']}</h2>
<p>{t['scenarios']}</p>
{table(["KPI", "Before", "Δ", "After", "Δ", "Clean"], kpi_rows)}
<p class="note">{t['quarantine']}</p>

<h2>{t['by_department']}</h2>
{bars(groups, series, scale, money)}
<p class="note">{t['clipped']}</p>

<h2>{t['detection']}</h2>
<p>{t['compared'].format(**context)}</p>
<h3>{t['glossary_title']}</h3>
<dl>{glossary}</dl>
{quality}
<h3>{t['detail']}</h3>
{table([t["anomaly"], "TP", "FP", "FN", "Precision", "Recall", "F1"], detail)}
<p class="note">{t['unit']}</p>

<h2>{t['limits']}</h2>
<ul>{limits}</ul>
</main>"""


# The choice is remembered when the browser allows storage; #es or #en in the address wins.
SCRIPT = """
function setLanguage(lang){
  document.documentElement.lang=lang;
  document.querySelectorAll('main').forEach(function(m){m.hidden=m.lang!==lang});
  document.querySelectorAll('.switch button').forEach(function(b){b.setAttribute('aria-pressed',b.value===lang)});
  try{localStorage.setItem('dqm-lang',lang)}catch(e){}
}
var saved=null;try{saved=localStorage.getItem('dqm-lang')}catch(e){}
var asked=location.hash.slice(1);
setLanguage(asked==='es'||asked==='en'?asked:saved==='es'?'es':'en');
"""


def render(path: Path, scenarios: dict, metrics: dict, context: dict) -> None:
    pages = "".join(section(lang, scenarios, metrics, context) for lang in TEXT)
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Data Quality: Before &amp; After</title><style>{CSS}</style></head><body>
<nav class="switch" aria-label="Language / Idioma">
<button type="button" value="en" aria-pressed="true" onclick="setLanguage(this.value)">English</button>
<button type="button" value="es" aria-pressed="false" onclick="setLanguage(this.value)">Español</button></nav>
{pages}
<script>{SCRIPT}</script>
</body></html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
