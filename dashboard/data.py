"""Chargement du graphe et des données du tableau de bord depuis Neo4j."""
import pandas as pd

EXPECTED_NODES = {"Ship":1,"Port":9,"WeatherZone":9,"Regulation":10,"Route":1,"Leg":5,"Waypoint":64,"WeatherPoint":9,"WeatherObs":1176,"Scenario":3}
EXPECTED_RELS = {"OPERATES":1,"HAS_LEG":5,"DEPARTS_FROM":5,"ARRIVES_AT":5,"HAS_WAYPOINT":64,"CROSSES":19,"SUBJECT_TO":10,"APPLIES_TO":23,"ALTERNATE_PORT":10,"IN_ZONE":9,"NEAR":5,"HAS_OBS":1176,"SETS":15}
SCEN_ID = {"économique":"economique","rapide":"rapide","confortable":"confortable"}   # memes noms que import_neo4j.cypher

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
        waypoints = q(s, """MATCH (l:Leg)-[:HAS_WAYPOINT]->(w:Waypoint)
            RETURN l.leg_id AS leg_id, w.seq AS seq, w.lat AS lat, w.lon AS lon ORDER BY leg_id, seq""")
        if waypoints.empty:
            waypoints = pd.DataFrame(columns=["leg_id", "seq", "lat", "lon"])
        graph = q(s, """MATCH (a)-[r]->(b) WHERE NOT a:WeatherObs AND NOT b:WeatherObs
            RETURN elementId(a) AS sid, labels(a)[0] AS stype, coalesce(a.name, a.leg_id, a.waypoint_id) AS sname,
                   type(r) AS rel, elementId(b) AS tid, labels(b)[0] AS ttype,
                   coalesce(b.name, b.leg_id, b.waypoint_id) AS tname""")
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
    d = dict(ship=ship, ports=ports, legs=legs, crosses=crosses, zones=zones, regs=regs, wx=wx, wpoints=wpoints, graph=graph,
             waypoints=waypoints, alternates=alts, source="Neo4j", counts=counts,
             label_counts=label_counts, rel_counts=rel_counts, cypher_constraints=cypher_constraints)
    return d

def _driver(uri, user, pwd):
    from neo4j import GraphDatabase
    return GraphDatabase.driver(uri, auth=(user, pwd))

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
