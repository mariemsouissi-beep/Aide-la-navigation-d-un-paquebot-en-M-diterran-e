"""Teste le chemin Neo4j du tableau de bord avec un FAUX serveur (reponses fabriquees a partir des CSV).
Il verifie la compatibilite des colonnes/types, pas la syntaxe Cypher (qui ne peut etre validee que par un vrai Neo4j)."""
import os, pandas as pd, numpy as np, neo4j, data as D
from pathlib import Path
DATA = Path(__file__).resolve().parent.parent / "data"
CSV = lambda n: pd.read_csv(DATA/f"{n}.csv")
def py(df): return [{k: (None if (isinstance(v, float) and np.isnan(v)) else (v.item() if hasattr(v, "item") else v)) for k, v in r.items()} for r in df.to_dict("records")]
class Rec(dict):
    def data(self): return dict(self)
class Res(list):
    def single(self): return self[0]
    def consume(self): return None
LOG = []
EMPTY_WAYPOINTS = False
def serve(c):
    LOG.append(c)
    for lab, f in [("Ship","ships"),("Port","ports"),("WeatherZone","zones"),("Regulation","regulations"),("WeatherPoint","weather_points")]:
        if f"(n:{lab}) RETURN properties(n)" in c:
            rows = py(CSV(f))
            if lab == "Port":
                for r in rows: r["pilotage_compulsory"] = r["pilotage_compulsory"] == "Yes"
            return Res(Rec(p=r) for r in rows)
    if "w.seq AS seq" in c and "HAS_WAYPOINT" in c:
        return Res([]) if EMPTY_WAYPOINTS else Res(Rec(r) for r in py(CSV("leg_waypoints")))
    if "elementId(a) AS sid" in c:
        return Res([Rec(sid=1, stype="Ship", sname="MSC World", rel="OPERATES", tid=2, ttype="Route", tname="Route 7 nuits")])
    if "RETURN l.leg_id AS leg_id, l.seq AS seq" in c:
        l = CSV("legs").merge(CSV("leg_weather_base")[["leg_id","mean_hs_m","max_hs_m","discomfort_sum_hs2","hours_above_2_5m"]], on="leg_id")
        for k in ["departure_local","arrival_local"]: l[k] = l[k].str.replace(" ", "T")
        return Res(Rec(r) for r in py(l[["leg_id","seq","from_unlocode","to_unlocode","distance_nm","available_hours","min_speed_kn_required","departure_local","arrival_local","mean_hs_m","max_hs_m","discomfort_sum_hs2","hours_above_2_5m"]]))
    if "-[c:CROSSES]->(z:WeatherZone) RETURN l.leg_id" in c: return Res(Rec(r) for r in py(CSV("leg_crosses_zone")))
    if "HAS_OBS" in c and "toString(o.time_utc)" in c:
        w = CSV("weather_hourly"); w["time_utc"] = w.time_utc + ":00Z"; return Res(Rec(r) for r in py(w[["point_id","time_utc","hs_m","period_s","swell_m","windwave_m","current_kmh"]]))
    if "ALTERNATE_PORT]->(b:Port)" in c: return Res(Rec(r) for r in py(CSV("alternate_ports")))
    if "labels(n) AS label" in c:
        counts = {k: v for k, v in D.EXPECTED_NODES.items() if not EMPTY_WAYPOINTS or k != "Waypoint"}
        return Res(Rec(label=k, n=v) for k, v in counts.items())
    if "type(r) AS type" in c:
        counts = {k: v for k, v in D.EXPECTED_RELS.items() if not EMPTY_WAYPOINTS or k != "HAS_WAYPOINT"}
        return Res(Rec(type=k, n=v) for k, v in counts.items())
    if "count(n) AS c" in c: return Res([Rec(c=1223 if EMPTY_WAYPOINTS else 1287)])
    if "count(r) AS c" in c: return Res([Rec(c=1283 if EMPTY_WAYPOINTS else 1347)])
    if "collect(DISTINCT z.name) AS zones" in c:
        cz = CSV("leg_crosses_zone").merge(CSV("zones")[["zone_id","name"]], on="zone_id"); rg = CSV("regulations")
        out = []
        for lid, g in cz.groupby("leg_id"):
            regs = rg[rg.applies_to.isin(g.zone_id)].name.unique().tolist(); out.append(Rec(leg_id=lid, zones=g.name.tolist(), regles=regs))
        return Res(out)
    return Res([])
class Tx:
    def run(self, c, **kw): LOG.append(("TX", c[:60], {k: len(v) if hasattr(v, "__len__") else v for k, v in kw.items()})); return Res(Rec(x) for x in [])
class Sess:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def run(self, c, **kw): return serve(c)
    def execute_read(self, fn): return fn(Tx2())
    def execute_write(self, fn): return fn(Tx())
class Tx2:
    def run(self, c):
        if "elementId(a)" in c: return [Rec(sid=1, stype="Ship", sname="MSC World", rel="OPERATES", tid=2, ttype="Route", tname="Route 7 nuits")]
        return [Rec(x=1)]
class Drv:
    def verify_connectivity(self): pass
    def session(self, database=None): return Sess()
    def close(self): pass
neo4j.GraphDatabase.driver = staticmethod(lambda uri, auth=None: Drv())

from streamlit.testing.v1 import AppTest
secret_names = ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD", "NEO4J_DATABASE")
old_values = {name: os.environ.get(name) for name in secret_names}
os.environ.update({
    "NEO4J_URI": "neo4j+s://example.databases.neo4j.io",
    "NEO4J_USER": "dashboard_reader",
    "NEO4J_PASSWORD": "mock-password",
    "NEO4J_DATABASE": "neo4j",
})
load_neo4j = D.load_neo4j
stale_loader_calls = []
def stale_loader(uri, user, pwd, database=None):
    result = load_neo4j(uri, user, pwd, database)
    result.pop("graph")
    stale_loader_calls.append(True)
    return result
D.load_neo4j = stale_loader
try:
    at = AppTest.from_file("app.py", default_timeout=120).run()
finally:
    D.load_neo4j = load_neo4j
    for name, value in old_values.items():
        if value is None: os.environ.pop(name, None)
        else: os.environ[name] = value

print("exceptions:", [e.value for e in at.exception]); print("sidebar errors:", [e.value for e in at.sidebar.error])
print("source:", [c.value for c in at.sidebar.caption][:1]); print("success:", [s.value[:80] for s in at.success])
print("metrics:", len(at.metric), "dataframes:", len(at.dataframe))
print("graphe - exceptions:", [e.value for e in at.exception], "| legendes:", [c.value[:50] for c in at.caption if "relations" in c.value])
assert not at.exception
assert stale_loader_calls
assert not at.sidebar.radio
assert not at.sidebar.text_input
assert any("Source active : **Neo4j**" in c.value for c in at.sidebar.caption)
assert not any("Enregistrer" in b.label for b in at.button)

EMPTY_WAYPOINTS = True
current_loader = D.load_neo4j
def legacy_waypoint_loader(uri, user, pwd, database=None):
    result = current_loader(uri, user, pwd, database)
    result["waypoints"] = pd.DataFrame()
    return result
D.load_neo4j = legacy_waypoint_loader
reload_button = next(b for b in at.sidebar.button if "Recharger depuis Neo4j" in b.label)
try:
    at = reload_button.click().run()
finally:
    D.load_neo4j = current_loader
assert not at.exception
assert any("points de tracé ne sont pas encore importés" in w.value for w in at.warning)
