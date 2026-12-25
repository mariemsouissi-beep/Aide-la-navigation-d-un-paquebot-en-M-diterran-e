"""Chargement des donnees : CSV local (par defaut) ou Neo4j (requetes Cypher)."""
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parent.parent / "data"

EXPECTED_NODES = {"Ship":1,"Port":9,"WeatherZone":9,"Regulation":10,"Route":1,"Leg":5,"WeatherPoint":9,"WeatherObs":1176,"Scenario":3}
EXPECTED_RELS = {"OPERATES":1,"HAS_LEG":5,"DEPARTS_FROM":5,"ARRIVES_AT":5,"CROSSES":19,"SUBJECT_TO":10,"APPLIES_TO":23,"ALTERNATE_PORT":10,"IN_ZONE":9,"NEAR":5,"HAS_OBS":1176,"SETS":15}
SCEN_ID = {"économique":"economique","rapide":"rapide","confortable":"confortable"}   # memes noms que import_neo4j.cypher

def _csv(n): return pd.read_csv(ROOT/f"{n}.csv")

def load_csv():
    legs = _csv("legs").merge(_csv("leg_weather_base")[["leg_id","mean_hs_m","max_hs_m","discomfort_sum_hs2","hours_above_2_5m"]], on="leg_id")
    return dict(ship=_csv("ships"), routes=_csv("routes"), ports=_csv("ports"), legs=legs, crosses=_csv("leg_crosses_zone"), zones=_csv("zones"),
                regs=_csv("regulations"), wx=_csv("weather_hourly"), wpoints=_csv("weather_points"), waypoints=_csv("leg_waypoints"),
                alternates=_csv("alternate_ports"), source="CSV local")


def graph_edges(data, results):
    """Build the graph explorer's edges from the bundled CSV data."""
    edges = []

    def add(source_id, source_type, source_name, relation, target_id, target_type, target_name):
        edges.append(dict(sid=source_id, stype=source_type, sname=source_name, rel=relation,
                          tid=target_id, ttype=target_type, tname=target_name))

    ship = data["ship"].iloc[0]
    ship_id = f"Ship:{ship['ship_id']}"
    ship_name = str(ship["name"])
    ports = data["ports"].set_index("unlocode")
    zones = data["zones"].set_index("zone_id")
    legs = data["legs"]
    routes = data["routes"]

    for route in routes.itertuples():
        route_id = f"Route:{route.route_id}"
        add(ship_id, "Ship", ship_name, "OPERATES", route_id, "Route", str(route.name))
        for leg in legs[legs.route_id == route.route_id].itertuples():
            leg_id = f"Leg:{leg.leg_id}"
            leg_name = f"Étape {leg.seq} · {ports.loc[leg.from_unlocode, 'name']} → {ports.loc[leg.to_unlocode, 'name']}"
            add(route_id, "Route", str(route.name), "HAS_LEG", leg_id, "Leg", leg_name)
            add(leg_id, "Leg", leg_name, "DEPARTS_FROM", f"Port:{leg.from_unlocode}", "Port",
                str(ports.loc[leg.from_unlocode, "name"]))
            add(leg_id, "Leg", leg_name, "ARRIVES_AT", f"Port:{leg.to_unlocode}", "Port",
                str(ports.loc[leg.to_unlocode, "name"]))

    for crossing in data["crosses"].itertuples():
        zone_name = str(zones.loc[crossing.zone_id, "name"])
        leg = legs[legs.leg_id == crossing.leg_id].iloc[0]
        leg_name = f"Étape {leg.seq} · {ports.loc[leg.from_unlocode, 'name']} → {ports.loc[leg.to_unlocode, 'name']}"
        add(f"Leg:{crossing.leg_id}", "Leg", leg_name, "CROSSES", f"WeatherZone:{crossing.zone_id}",
            "WeatherZone", zone_name)

    for regulation in data["regs"].itertuples():
        regulation_id = f"Regulation:{regulation.reg_id}"
        regulation_name = str(regulation.name)
        add(ship_id, "Ship", ship_name, "SUBJECT_TO", regulation_id, "Regulation", regulation_name)
        if regulation.applies_to in zones.index:
            add(regulation_id, "Regulation", regulation_name, "APPLIES_TO",
                f"WeatherZone:{regulation.applies_to}", "WeatherZone",
                str(zones.loc[regulation.applies_to, "name"]))
        elif regulation.applies_to == "ports":
            for port in data["ports"].itertuples():
                add(regulation_id, "Regulation", regulation_name, "APPLIES_TO",
                    f"Port:{port.unlocode}", "Port", str(port.name))

    for alternate in data["alternates"].itertuples():
        source_name = str(ports.loc[alternate.unlocode, "name"])
        target_name = str(ports.loc[alternate.alternate_unlocode, "name"])
        add(f"Port:{alternate.unlocode}", "Port", source_name, "ALTERNATE_PORT",
            f"Port:{alternate.alternate_unlocode}", "Port", target_name)
        arriving_legs = legs[legs.to_unlocode == alternate.unlocode]
        for leg in arriving_legs.itertuples():
            leg_name = f"Étape {leg.seq} · {ports.loc[leg.from_unlocode, 'name']} → {ports.loc[leg.to_unlocode, 'name']}"
            add(f"Leg:{leg.leg_id}", "Leg", leg_name, "ALTERNATE_PORT",
                f"Port:{alternate.alternate_unlocode}", "Port", target_name)

    for point in data["wpoints"].itertuples():
        point_id = f"WeatherPoint:{point.point_id}"
        point_name = str(point.name)
        add(point_id, "WeatherPoint", point_name, "IN_ZONE",
            f"WeatherZone:{point.zone_id}", "WeatherZone", str(zones.loc[point.zone_id, "name"]))
        if pd.notna(point.nearest_port) and point.nearest_port in ports.index:
            add(point_id, "WeatherPoint", point_name, "NEAR",
                f"Port:{point.nearest_port}", "Port", str(ports.loc[point.nearest_port, "name"]))

    for scenario, frame in results.items():
        scenario_id = f"Scenario:{scenario}"
        for row in frame.itertuples():
            leg = legs[legs.leg_id == row.leg_id].iloc[0]
            leg_name = f"Étape {leg.seq} · {ports.loc[leg.from_unlocode, 'name']} → {ports.loc[leg.to_unlocode, 'name']}"
            add(scenario_id, "Scenario", str(scenario), "SETS",
                f"Leg:{row.leg_id}", "Leg", leg_name)

    return pd.DataFrame(edges, columns=["sid", "stype", "sname", "rel", "tid", "ttype", "tname"])


def load_neo4j(uri, user, pwd, database=None):
    from neo4j import GraphDatabase
    drv = GraphDatabase.driver(uri, auth=(user, pwd)); drv.verify_connectivity()
    def q(s, cypher): return pd.DataFrame([r.data() for r in s.run(cypher)])
    with drv.session(database=database) as s:
        props = lambda label: pd.DataFrame([r["p"] for r in s.run(f"MATCH (n:{label}) RETURN properties(n) AS p")])
        ship, ports, zones, regs, wpoints = props("Ship"), props("Port"), props("WeatherZone"), props("Regulation"), props("WeatherPoint")
        legs = q(s, """MATCH (l:Leg)-[:DEPARTS_FROM]->(a:Port), (l)-[:ARRIVES_AT]->(b:Port)
            RETURN l.leg_id AS leg_id, l.seq AS seq, a.unlocode AS from_unlocode, b.unlocode AS to_unlocode,
                   l.distance_nm AS distance_nm, l.available_hours AS available_hours,
                   l.min_speed_kn_required AS min_speed_kn_required, toString(l.departure_local) AS departure_local,
                   toString(l.arrival_local) AS arrival_local, l.mean_hs_m AS mean_hs_m, l.max_hs_m AS max_hs_m,
                   l.discomfort_sum_hs2 AS discomfort_sum_hs2, l.hours_above_2_5m AS hours_above_2_5m ORDER BY seq""")
        crosses = q(s, "MATCH (l:Leg)-[c:CROSSES]->(z:WeatherZone) RETURN l.leg_id AS leg_id, z.zone_id AS zone_id, c.pct_of_leg AS pct_of_leg")
        wx = q(s, """MATCH (w:WeatherPoint)-[:HAS_OBS]->(o:WeatherObs)
            RETURN w.point_id AS point_id, toString(o.time_utc) AS time_utc, o.hs_m AS hs_m, o.period_s AS period_s,
                   o.swell_m AS swell_m, o.windwave_m AS windwave_m, o.current_kmh AS current_kmh""")
        alts = q(s, "MATCH (a:Port)-[:ALTERNATE_PORT]->(b:Port) RETURN a.unlocode AS unlocode, b.unlocode AS alternate_unlocode")
        label_counts = q(s, "MATCH (n) UNWIND labels(n) AS label RETURN label, count(*) AS n")
        rel_counts = q(s, "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS n")
        cypher_constraints = q(s, """MATCH (l:Leg)-[:CROSSES]->(z:WeatherZone)<-[:APPLIES_TO]-(g:Regulation)
            RETURN l.leg_id AS leg_id, collect(DISTINCT z.name) AS zones, collect(DISTINCT g.name) AS regles ORDER BY leg_id""")
        counts = {"nœuds": s.run("MATCH (n) RETURN count(n) AS c").single()["c"], "relations": s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]}
    drv.close()
    d = dict(ship=ship, ports=ports, legs=legs, crosses=crosses, zones=zones, regs=regs, wx=wx, wpoints=wpoints,
             waypoints=_csv("leg_waypoints"), alternates=alts, source="Neo4j", counts=counts,
             label_counts=label_counts, rel_counts=rel_counts, cypher_constraints=cypher_constraints)
    return d


def _driver(uri, user, pwd):
    from neo4j import GraphDatabase
    return GraphDatabase.driver(uri, auth=(user, pwd))

def run_read(uri, user, pwd, database, query):
    """Execute une requete Cypher en LECTURE SEULE et renvoie un DataFrame."""
    drv = _driver(uri, user, pwd)
    try:
        with drv.session(database=database or None) as s:
            return pd.DataFrame(s.execute_read(lambda tx: [r.data() for r in tx.run(query)]))
    finally: drv.close()

def write_scenarios(uri, user, pwd, database, res, params):
    """Reecrit les resultats d'optimisation dans Neo4j : (Scenario)-[:SETS {vitesse, duree, ...}]->(Leg)."""
    import json
    rows = [dict(scenario=SCEN_ID[sc], leg_id=r.leg_id, speed_kn=float(r.speed_kn), hours=float(r.hours), fuel_t=float(r.fuel_t),
                 co2_t=float(r.co2_t), cost_eur=float(r.cost_eur), discomfort=float(r.discomfort), pelagos_check=str(r.pelagos))
            for sc, df in res.items() for r in df.itertuples()]
    cypher = """UNWIND $rows AS r
        MATCH (l:Leg {leg_id:r.leg_id})
        MERGE (sc:Scenario {name:r.scenario}) SET sc.params=$params, sc.updated=toString(datetime())
        MERGE (sc)-[x:SETS]->(l)
        SET x.speed_kn=r.speed_kn, x.hours=r.hours, x.fuel_t=r.fuel_t, x.co2_t=r.co2_t, x.cost_eur=r.cost_eur,
            x.discomfort=r.discomfort, x.pelagos_check=r.pelagos_check"""
    drv = _driver(uri, user, pwd)
    try:
        with drv.session(database=database or None) as s:
            s.execute_write(lambda tx: tx.run(cypher, rows=rows, params=json.dumps(params)).consume())
    finally: drv.close()
    return len(rows)
