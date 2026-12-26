"""Charge les CSV de data/ dans Neo4j avec le driver Python (alternative a LOAD CSV : pas besoin du dossier import,
fonctionne aussi avec Neo4j Aura).
Usage :  pip install neo4j pandas
         python load_to_neo4j.py --uri bolt://localhost:7687 --user neo4j [--database neo4j] [--reset]
         (Aura : --uri neo4j+s://xxxx.databases.neo4j.io)"""
import argparse, getpass, json
from pathlib import Path
import pandas as pd
from neo4j import GraphDatabase
D = Path(__file__).resolve().parent.parent / "data"

def rows(name, batch=None):
    df = pd.read_csv(D/f"{name}.csv").astype(object); df = df.where(pd.notna(df), None); return df.to_dict("records")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--uri", default="bolt://localhost:7687"); ap.add_argument("--user", default="neo4j")
    ap.add_argument("--password"); ap.add_argument("--database", default=None); ap.add_argument("--reset", action="store_true", help="supprime tout le graphe avant l'import")
    a = ap.parse_args(); password = a.password if a.password is not None else getpass.getpass("Mot de passe Neo4j : ")
    drv = GraphDatabase.driver(a.uri, auth=(a.user, password)); drv.verify_connectivity()
    def run(s, cypher, **kw): s.run(cypher, **kw).consume()
    def bulk(s, name, cypher, conv=None, batch=500):
        data = rows(name)
        if conv: data = [conv(r) for r in data]
        for i in range(0, len(data), batch): run(s, cypher, rows=data[i:i+batch])
        print(f"  {name}: {len(data)} lignes")
    with drv.session(database=a.database) as s:
        if a.reset: run(s, "MATCH (n) DETACH DELETE n"); print("Graphe vidé")
        for lab, key in [("Ship","ship_id"),("Port","unlocode"),("WeatherZone","zone_id"),("Regulation","reg_id"),("Route","route_id"),("Leg","leg_id"),("Waypoint","waypoint_id"),("WeatherPoint","point_id")]:
            run(s, f"CREATE CONSTRAINT {lab.lower()}_key IF NOT EXISTS FOR (n:{lab}) REQUIRE n.{key} IS UNIQUE")
        bulk(s, "ports", "UNWIND $rows AS r MERGE (p:Port {unlocode:r.unlocode}) SET p += r", lambda r: {**r, "pilotage_compulsory": r["pilotage_compulsory"] == "Yes"})
        bulk(s, "ships", "UNWIND $rows AS r MERGE (n:Ship {ship_id:r.ship_id}) SET n += r")
        bulk(s, "zones", "UNWIND $rows AS r MERGE (n:WeatherZone {zone_id:r.zone_id}) SET n += r")
        bulk(s, "regulations", "UNWIND $rows AS r MERGE (n:Regulation {reg_id:r.reg_id}) SET n += r")
        run(s, "MATCH (g:Regulation), (z:WeatherZone) WHERE g.applies_to = z.zone_id MERGE (g)-[:APPLIES_TO]->(z)")
        run(s, "MATCH (g:Regulation {applies_to:'ports'}), (p:Port) MERGE (g)-[:APPLIES_TO]->(p)")
        run(s, "MATCH (sh:Ship), (g:Regulation) MERGE (sh)-[:SUBJECT_TO]->(g)")
        bulk(s, "routes", "UNWIND $rows AS r MERGE (rt:Route {route_id:r.route_id}) SET rt.name=r.name WITH rt, r MATCH (sh:Ship {ship_id:r.ship_id}) MERGE (sh)-[:OPERATES]->(rt)")
        bulk(s, "legs", """UNWIND $rows AS r
            MATCH (rt:Route {route_id:r.route_id}), (a:Port {unlocode:r.from_unlocode}), (b:Port {unlocode:r.to_unlocode})
            MERGE (l:Leg {leg_id:r.leg_id})
            SET l.seq=r.seq, l.distance_nm=r.distance_nm, l.available_hours=r.available_hours, l.min_speed_kn_required=r.min_speed_kn_required,
                l.departure_local=localdatetime(replace(r.departure_local,' ','T')), l.arrival_local=localdatetime(replace(r.arrival_local,' ','T'))
            MERGE (rt)-[:HAS_LEG]->(l) MERGE (l)-[:DEPARTS_FROM]->(a) MERGE (l)-[:ARRIVES_AT]->(b)""")
        bulk(s, "leg_waypoints", """UNWIND $rows AS r
            MATCH (l:Leg {leg_id:r.leg_id})
            MERGE (w:Waypoint {waypoint_id:r.leg_id + '_' + toString(r.seq)})
            SET w.seq=toInteger(r.seq), w.lat=toFloat(r.lat), w.lon=toFloat(r.lon)
            MERGE (l)-[:HAS_WAYPOINT]->(w)""")
        bulk(s, "leg_crosses_zone", "UNWIND $rows AS r MATCH (l:Leg {leg_id:r.leg_id}), (z:WeatherZone {zone_id:r.zone_id}) MERGE (l)-[c:CROSSES]->(z) SET c.pct_of_leg=r.pct_of_leg")
        bulk(s, "alternate_ports", "UNWIND $rows AS r MATCH (a:Port {unlocode:r.unlocode}), (b:Port {unlocode:r.alternate_unlocode}) MERGE (a)-[:ALTERNATE_PORT]->(b)")
        run(s, "MATCH (l:Leg)-[:ARRIVES_AT]->(p:Port)-[:ALTERNATE_PORT]->(alt:Port) MERGE (l)-[:ALTERNATE_PORT]->(alt)")
        bulk(s, "weather_points", """UNWIND $rows AS r MERGE (w:WeatherPoint {point_id:r.point_id})
            SET w.name=r.name, w.role=r.role, w.lat=r.lat, w.lon=r.lon, w.has_waves=r.has_waves, w.has_current=r.has_current
            WITH w, r MATCH (z:WeatherZone {zone_id:r.zone_id}) MERGE (w)-[:IN_ZONE]->(z)
            WITH w, r WHERE r.nearest_port IS NOT NULL MATCH (p:Port {unlocode:r.nearest_port}) MERGE (w)-[:NEAR]->(p)""")
        bulk(s, "weather_hourly", """UNWIND $rows AS r MATCH (w:WeatherPoint {point_id:r.point_id})
            CREATE (o:WeatherObs {time_utc:datetime(replace(r.time_utc,' ','T')+'Z'), hs_m:r.hs_m, period_s:r.period_s, swell_m:r.swell_m, windwave_m:r.windwave_m, current_kmh:r.current_kmh})
            CREATE (w)-[:HAS_OBS]->(o)""")
        bulk(s, "leg_weather_base", "UNWIND $rows AS r MATCH (l:Leg {leg_id:r.leg_id}) SET l.mean_hs_m=r.mean_hs_m, l.max_hs_m=r.max_hs_m, l.discomfort_sum_hs2=r.discomfort_sum_hs2, l.hours_above_2_5m=r.hours_above_2_5m")
        bulk(s, "scenarios_results", """UNWIND $rows AS r MATCH (l:Leg {leg_id:r.leg_id}) MERGE (sc:Scenario {name:r.scenario}) MERGE (sc)-[x:SETS]->(l)
            SET x.speed_kn=r.speed_kn, x.hours=r.hours, x.fuel_t=r.fuel_t, x.co2_t=r.co2_t, x.cost_eur=r.cost_eur, x.discomfort=r.discomfort_hs2h, x.pelagos_check=r.pelagos_check""")
        n = s.run("MATCH (n) RETURN count(n) AS c").single()["c"]; r_ = s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
        print(f"\nTerminé : {n} nœuds, {r_} relations (attendu : 1287 et 1347)")
    drv.close()

if __name__ == "__main__": main()
