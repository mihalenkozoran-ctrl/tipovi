import json
from datetime import date

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from db import get_conn
from predict import matrica, verovatnoce

app = FastAPI()

PAGE = """<!DOCTYPE html>
<html lang="bs">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tipovi — zvanicna knjiga</title>
<style>
 body { font-family: Arial, sans-serif; background: #0f172a; color: #e2e8f0; padding: 16px; margin: 0; }
 h1 { font-size: 20px; }
 h2 { font-size: 17px; margin-top: 26px; color: #4ade80; }
 table { border-collapse: collapse; width: 100%; margin-top: 10px; }
 th, td { padding: 8px 10px; text-align: center; border-bottom: 1px solid #1e293b; }
 th { background: #1e293b; font-size: 12px; }
 td.ime { text-align: left; font-weight: bold; }
 tr:hover { background: #16213b; }
 .jac { color: #4ade80; font-weight: bold; }
 .plus { color: #4ade80; font-weight: bold; }
 .minus { color: #f87171; font-weight: bold; }
 .oznaka { background:#16a34a; color:white; padding:2px 8px; border-radius:4px; font-size:12px; }
 table.t1 td { font-size: 19px; padding: 13px 10px; }
 table.t1 th { font-size: 13px; }
 table.t2 td { font-size: 16px; padding: 10px; }
 .stat td, .stat th { font-size: 12px; padding: 6px 8px; }
 .prazno { color:#94a3b8; font-style:italic; }
</style>
</head>
<body>
<h1>⭐ Najbolji tip — {dan}</h1>
<table class="t1">
<tr><th>Utakmica</th><th>Tip</th><th>Kvota</th><th>Model</th><th>Value</th><th></th></tr>
{top1}
</table>

<h2>📊 Statistika — najbolji tip</h2>
<table class="stat">
<tr><th>Tiketa</th><th>Pogodaka</th><th>Promasaja</th><th>Procenat</th><th>Profit</th><th>ROI</th></tr>
{stat_top1}
</table>

<h2>🥈 Sljedeća dva</h2>
<table class="t2">
<tr><th>Utakmica</th><th>Tip</th><th>Kvota</th><th>Model</th><th>Value</th><th></th></tr>
{top23}
</table>

<h2>📊 Statistika — sljedeća dva</h2>
<table class="stat">
<tr><th>Tiketa</th><th>Pogodaka</th><th>Promasaja</th><th>Procenat</th><th>Profit</th><th>ROI</th></tr>
{stat_top23}
</table>

<h2>Ostali tiketi ({broj_ostalo})</h2>
<table>
<tr><th>Utakmica</th><th>Tip</th><th>Kvota</th><th>Model</th><th>Value</th><th></th></tr>
{ostali}
</table>

<h2>📊 Statistika — ukupno ({zatvoreno} razreseno)</h2>
<table class="stat">
<tr><th>Tiketa</th><th>Pogodaka</th><th>Promasaja</th><th>Procenat</th><th>Profit (uniti)</th><th>ROI</th></tr>
{ukupno}
</table>
<table class="stat">
<tr><th>Tip</th><th>Tiketa</th><th>Pogodaka</th><th>Procenat</th><th>Profit</th><th>ROI</th></tr>
{po_tipu}
</table>

<h2>🔍 Analiza — sve utakmice ({broj_mec}) <span style="font-size:12px;color:#94a3b8">(nije predlog za igru)</span></h2>
<table>
<tr><th>Liga</th><th>Utakmica</th><th>1</th><th>X</th><th>2</th>
<th>1X</th><th>X2</th><th>12</th><th>V1.5</th><th>V2.5</th><th>V3.5</th><th>BTTS</th></tr>
{mecevi}
</table>
</body>
</html>"""


def statistika(conn):
    uk = conn.execute("""
        SELECT COUNT(*) n,
               SUM(CASE WHEN status='WON' THEN 1 ELSE 0 END) won,
               SUM(CASE WHEN status='LOST' THEN 1 ELSE 0 END) lost,
               SUM(CASE WHEN status IN ('WON','LOST') THEN profit ELSE 0 END) profit
        FROM tips
    """).fetchone()
    po_tipu = conn.execute("""
        SELECT tip, COUNT(*) n,
               SUM(CASE WHEN status='WON' THEN 1 ELSE 0 END) won,
               SUM(CASE WHEN status IN ('WON','LOST') THEN profit ELSE 0 END) profit
        FROM tips WHERE status IN ('WON','LOST')
        GROUP BY tip ORDER BY profit DESC
    """).fetchall()
    po_klasi = conn.execute("""
        SELECT klasa, COUNT(*) n,
               SUM(CASE WHEN status='WON' THEN 1 ELSE 0 END) won,
               SUM(CASE WHEN status IN ('WON','LOST') THEN profit ELSE 0 END) profit
        FROM (
            SELECT status, profit,
                   CASE WHEN ROW_NUMBER() OVER (PARTITION BY datum ORDER BY value DESC) = 1 THEN 'TOP1'
                        WHEN ROW_NUMBER() OVER (PARTITION BY datum ORDER BY value DESC) <= 3 THEN 'TOP23'
                        ELSE 'OSTALI' END AS klasa
            FROM tips
            WHERE status IN ('WON','LOST')
        )
        GROUP BY klasa
    """).fetchall()
    return uk, po_tipu, {r["klasa"]: r for r in po_klasi}


def svi_podaci():
    with open("model.json", encoding="utf-8") as f:
        model = json.load(f)

    conn = get_conn()
    danas = date.today().isoformat()

    tiketi = [(r["value"], r["utakmica"], r["tip"], r["kvota"], r["verovatnoca"])
              for r in conn.execute(
                  "SELECT * FROM tips WHERE status='OPEN' AND datum=? ORDER BY value DESC",
                  (danas,))]

    utakmice = conn.execute("""
        SELECT id, datum, liga, domacin, gost
        FROM fixtures WHERE odigrano = 0 ORDER BY datum
    """).fetchall()
    mecevi = []
    for u in utakmice:
        if u["domacin"] not in model["timovi"] or u["gost"] not in model["timovi"]:
            continue
        v = verovatnoce(matrica(model, u["domacin"], u["gost"]))
        ime = f"{u['domacin']} — {u['gost']}"
        celije = "".join(f"<td>{round(v[k] * 100)}%</td>"
                         for k in ["1", "X", "2", "1X", "X2", "12", "v15", "v25", "v35", "btts"])
        mecevi.append(f"<tr><td style='color:#94a3b8;font-size:12px'>{u['liga']}</td>"
                      f"<td class='ime'>{ime}</td>{celije}</tr>")

    uk, po_tipu, po_klasi = statistika(conn)
    conn.close()
    return tiketi, mecevi, uk, po_tipu, po_klasi


def red_tiketa(value, ime, oznaka, kvota, p):
    return (f"<tr class='tip'><td class='ime'>{ime}</td><td>{oznaka}</td>"
            f"<td>{kvota:.2f}</td><td>{round(p*100)}%</td>"
            f"<td class='jac'>{value:.2f}</td><td><span class='oznaka'>ZA IGRU</span></td></tr>")


def red_stat(r):
    if r is None or r["n"] == 0:
        return "<tr><td colspan='6' class='prazno'>Jos nema razresenih tiketa u ovoj grupi.</td></tr>"
    p = r["profit"] or 0
    k = "plus" if p >= 0 else "minus"
    lost = r["n"] - r["won"]
    return (f"<tr><td>{r['n']}</td><td>{r['won']}</td><td>{lost}</td>"
            f"<td>{r['won']/r['n']*100:.0f}%</td>"
            f"<td class='{k}'>{p:+.1f}</td><td class='{k}'>{p/r['n']*100:+.0f}%</td></tr>")


@app.get("/", response_class=HTMLResponse)
def pocetna():
    tiketi, mecevi, uk, po_tipu, po_klasi = svi_podaci()
    danas = date.today().isoformat()

    top1 = tiketi[:1]
    top23 = tiketi[1:3]
    ostalo = tiketi[3:]

    redovi_1 = "".join(red_tiketa(*t) for t in top1) or \
        "<tr><td colspan='6' class='prazno'>Danas nema tiketa.</td></tr>"
    redovi_23 = "".join(red_tiketa(*t) for t in top23) or \
        "<tr><td colspan='6' class='prazno'>Nema.</td></tr>"
    redovi_o = "".join(red_tiketa(*t) for t in ostalo) or \
        "<tr><td colspan='6' class='prazno'>Nema.</td></tr>"

    zatvoreno = (uk["won"] or 0) + (uk["lost"] or 0)
    profit = uk["profit"] or 0
    if zatvoreno:
        procenat = uk["won"] / zatvoreno * 100
        roi = profit / zatvoreno * 100
    else:
        procenat = roi = 0
    klasa = "plus" if profit >= 0 else "minus"
    ukupno = (f"<tr><td>{zatvoreno}</td><td>{uk['won'] or 0}</td><td>{uk['lost'] or 0}</td>"
              f"<td>{procenat:.0f}%</td><td class='{klasa}'>{profit:+.1f}</td>"
              f"<td class='{klasa}'>{roi:+.1f}%</td></tr>")

    redovi_p = ""
    for r in po_tipu:
        p = r["profit"] or 0
        k = "plus" if p >= 0 else "minus"
        redovi_p += (f"<tr><td class='ime'>{r['tip']}</td><td>{r['n']}</td>"
                     f"<td>{r['won']}</td><td>{r['won']/r['n']*100:.0f}%</td>"
                     f"<td class='{k}'>{p:+.1f}</td>"
                     f"<td class='{k}'>{p/r['n']*100:+.0f}%</td></tr>")
    if not redovi_p:
        redovi_p = "<tr><td colspan='6' class='prazno'>Jos nema razresenih tiketa.</td></tr>"

    return (PAGE.replace("{dan}", danas)
                .replace("{top1}", redovi_1)
                .replace("{top23}", redovi_23)
                .replace("{broj_ostalo}", str(len(ostalo)))
                .replace("{ostali}", redovi_o)
                .replace("{stat_top1}", red_stat(po_klasi.get("TOP1")))
                .replace("{stat_top23}", red_stat(po_klasi.get("TOP23")))
                .replace("{zatvoreno}", str(zatvoreno))
                .replace("{ukupno}", ukupno)
                .replace("{po_tipu}", redovi_p)
                .replace("{broj_mec}", str(len(mecevi)))
                .replace("{mecevi}", "".join(mecevi)))
