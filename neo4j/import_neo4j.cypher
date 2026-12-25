// ===== IMPORT NEO4J =====
// 1) Copier TOUT le contenu du dossier data/ dans le dossier "import" de Neo4j (Neo4j Desktop : Open folder > Import)
// 2) Executer ce script bloc par bloc dans Neo4j Browser (ou cypher-shell -f)

CREATE CONSTRAINT ship_id IF NOT EXISTS FOR (n:Ship) REQUIRE n.ship_id IS UNIQUE;
CREATE CONSTRAINT port_id IF NOT EXISTS FOR (n:Port) REQUIRE n.unlocode IS UNIQUE;
CREATE CONSTRAINT zone_id IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.zone_id IS UNIQUE;
CREATE CONSTRAINT reg_id  IF NOT EXISTS FOR (n:Regulation) REQUIRE n.reg_id IS UNIQUE;
CREATE CONSTRAINT route_id IF NOT EXISTS FOR (n:Route) REQUIRE n.route_id IS UNIQUE;
CREATE CONSTRAINT leg_id  IF NOT EXISTS FOR (n:Leg) REQUIRE n.leg_id IS UNIQUE;
CREATE CONSTRAINT waypoint_id IF NOT EXISTS FOR (n:Waypoint) REQUIRE n.waypoint_id IS UNIQUE;
CREATE CONSTRAINT wpoint_id IF NOT EXISTS FOR (n:WeatherPoint) REQUIRE n.point_id IS UNIQUE;

// --- Ports (donnees reelles NGA WPI)
LOAD CSV WITH HEADERS FROM 'file:///ports.csv' AS r
MERGE (p:Port {unlocode:r.unlocode})
SET p.name=r.name, p.role=r.role, p.country=r.country, p.lat=toFloat(r.lat), p.lon=toFloat(r.lon),
    p.channel_depth_m=toFloat(r.channel_depth_m), p.cargo_pier_depth_m=toFloat(r.cargo_pier_depth_m),
    p.depth_ref_m=toFloat(r.depth_ref_m), p.harbor_size=r.harbor_size, p.shelter=r.shelter,
    p.pilotage_compulsory=(r.pilotage_compulsory='Yes'), p.wpi_number=toInteger(r.wpi_number);

// --- Navire
LOAD CSV WITH HEADERS FROM 'file:///ships.csv' AS r
MERGE (s:Ship {ship_id:r.ship_id})
SET s.name=r.name, s.operator=r.operator, s.class=r.class, s.gross_tonnage=toInteger(r.gross_tonnage),
    s.loa_m=toFloat(r.loa_m), s.beam_m=toFloat(r.beam_m), s.height_m=toFloat(r.height_m), s.draft_m=toFloat(r.draft_m),
    s.max_speed_kn=toFloat(r.max_speed_kn), s.service_speed_kn=toFloat(r.service_speed_kn),
    s.passengers_max=toInteger(r.passengers_max), s.crew=toInteger(r.crew), s.cabins=toInteger(r.cabins),
    s.fuel_type=r.fuel_type, s.hotel_load_t_per_h=toFloat(r.hotel_load_t_per_h), s.k_cubic=toFloat(r.k_cubic),
    s.co2_t_per_t_fuel=toFloat(r.co2_t_per_t_fuel);

// --- Zones
LOAD CSV WITH HEADERS FROM 'file:///zones.csv' AS r
MERGE (z:WeatherZone {zone_id:r.zone_id})
SET z.name=r.name, z.type=r.type, z.lat_min=toFloat(r.lat_min), z.lat_max=toFloat(r.lat_max),
    z.lon_min=toFloat(r.lon_min), z.lon_max=toFloat(r.lon_max), z.description=r.description;

// --- Reglementations
LOAD CSV WITH HEADERS FROM 'file:///regulations.csv' AS r
MERGE (g:Regulation {reg_id:r.reg_id})
SET g.name=r.name, g.authority=r.authority, g.level=r.level, g.description=r.description,
    g.param=r.param, g.value=toFloat(r.value), g.applies_to=r.applies_to;
MATCH (g:Regulation), (z:WeatherZone) WHERE g.applies_to = z.zone_id MERGE (g)-[:APPLIES_TO]->(z);
MATCH (g:Regulation {applies_to:'ports'}), (p:Port) MERGE (g)-[:APPLIES_TO]->(p);
MATCH (s:Ship), (g:Regulation) MERGE (s)-[:SUBJECT_TO]->(g);

// --- Route, etapes, ports de depart/arrivee
LOAD CSV WITH HEADERS FROM 'file:///routes.csv' AS r
MERGE (rt:Route {route_id:r.route_id}) SET rt.name=r.name
WITH rt, r MATCH (s:Ship {ship_id:r.ship_id}) MERGE (s)-[:OPERATES]->(rt);

LOAD CSV WITH HEADERS FROM 'file:///legs.csv' AS r
MATCH (rt:Route {route_id:r.route_id}), (a:Port {unlocode:r.from_unlocode}), (b:Port {unlocode:r.to_unlocode})
MERGE (l:Leg {leg_id:r.leg_id})
SET l.seq=toInteger(r.seq), l.distance_nm=toFloat(r.distance_nm), l.available_hours=toFloat(r.available_hours),
    l.min_speed_kn_required=toFloat(r.min_speed_kn_required),
    l.departure_local=localdatetime(replace(r.departure_local,' ','T')), l.arrival_local=localdatetime(replace(r.arrival_local,' ','T'))
MERGE (rt)-[:HAS_LEG]->(l) MERGE (l)-[:DEPARTS_FROM]->(a) MERGE (l)-[:ARRIVES_AT]->(b);

// --- Points de trace des etapes
LOAD CSV WITH HEADERS FROM 'file:///leg_waypoints.csv' AS r
MATCH (l:Leg {leg_id:r.leg_id})
MERGE (w:Waypoint {waypoint_id:r.leg_id + '_' + r.seq})
SET w.seq=toInteger(r.seq), w.lat=toFloat(r.lat), w.lon=toFloat(r.lon)
MERGE (l)-[:HAS_WAYPOINT]->(w);

// --- Zones traversees
LOAD CSV WITH HEADERS FROM 'file:///leg_crosses_zone.csv' AS r
MATCH (l:Leg {leg_id:r.leg_id}), (z:WeatherZone {zone_id:r.zone_id})
MERGE (l)-[c:CROSSES]->(z) SET c.pct_of_leg=toFloat(r.pct_of_leg);

// --- Ports de repli
LOAD CSV WITH HEADERS FROM 'file:///alternate_ports.csv' AS r
MATCH (a:Port {unlocode:r.unlocode}), (b:Port {unlocode:r.alternate_unlocode})
MERGE (a)-[:ALTERNATE_PORT]->(b);
MATCH (l:Leg)-[:ARRIVES_AT]->(p:Port)-[:ALTERNATE_PORT]->(alt:Port) MERGE (l)-[:ALTERNATE_PORT]->(alt);

// --- Points meteo + observations horaires (Open-Meteo Marine, reel)
LOAD CSV WITH HEADERS FROM 'file:///weather_points.csv' AS r
MERGE (w:WeatherPoint {point_id:toInteger(r.point_id)})
SET w.name=r.name, w.role=r.role, w.lat=toFloat(r.lat), w.lon=toFloat(r.lon),
    w.has_waves=(r.has_waves='True'), w.has_current=(r.has_current='True')
WITH w, r MATCH (z:WeatherZone {zone_id:r.zone_id}) MERGE (w)-[:IN_ZONE]->(z)
WITH w, r WHERE r.nearest_port <> '' MATCH (p:Port {unlocode:r.nearest_port}) MERGE (w)-[:NEAR]->(p);

LOAD CSV WITH HEADERS FROM 'file:///weather_hourly.csv' AS r
MATCH (w:WeatherPoint {point_id:toInteger(r.point_id)})
CREATE (o:WeatherObs {time_utc:datetime(replace(r.time_utc,' ','T')+'Z'), hs_m:toFloat(r.hs_m), period_s:toFloat(r.period_s),
   swell_m:toFloat(r.swell_m), windwave_m:toFloat(r.windwave_m), current_kmh:toFloat(r.current_kmh)})
CREATE (w)-[:HAS_OBS]->(o);

// --- Meteo par etape (base) et scenarios
LOAD CSV WITH HEADERS FROM 'file:///leg_weather_base.csv' AS r
MATCH (l:Leg {leg_id:r.leg_id})
SET l.mean_hs_m=toFloat(r.mean_hs_m), l.max_hs_m=toFloat(r.max_hs_m), l.discomfort_sum_hs2=toFloat(r.discomfort_sum_hs2),
    l.hours_above_2_5m=toInteger(r.hours_above_2_5m);

LOAD CSV WITH HEADERS FROM 'file:///scenarios_results.csv' AS r
MATCH (l:Leg {leg_id:r.leg_id})
MERGE (sc:Scenario {name:r.scenario})
MERGE (sc)-[x:SETS]->(l)
SET x.speed_kn=toFloat(r.speed_kn), x.hours=toFloat(r.hours), x.fuel_t=toFloat(r.fuel_t), x.co2_t=toFloat(r.co2_t),
    x.cost_eur=toFloat(r.cost_eur), x.discomfort=toFloat(r.discomfort_hs2h), x.pelagos_check=r.pelagos_check;

// ===== VERIFICATIONS =====
// MATCH (n) RETURN labels(n)[0] AS type, count(*) AS n ORDER BY n DESC;
// 1) Ports compatibles avec le navire (marge 10 % sur le tirant d'eau = hypothese)
// MATCH (s:Ship), (p:Port) RETURN p.name, p.depth_ref_m, round(s.draft_m*1.1*10)/10 AS requis, p.depth_ref_m >= s.draft_m*1.1 AS compatible;
// 2) Contraintes applicables a chaque etape
// MATCH (l:Leg)-[:CROSSES]->(z:WeatherZone)<-[:APPLIES_TO]-(g:Regulation) RETURN l.leg_id, collect(DISTINCT z.name) AS zones, collect(DISTINCT g.name) AS regles ORDER BY l.leg_id;
// 3) Comparaison des scenarios
// MATCH (sc:Scenario)-[x:SETS]->(l:Leg) RETURN sc.name, round(sum(x.hours)*10)/10 AS heures, round(sum(x.fuel_t)) AS carburant_t, round(sum(x.co2_t)) AS co2_t, round(sum(x.cost_eur)) AS cout_eur;
// 4) Etapes dont le port d'arrivee a un repli
// MATCH (l:Leg)-[:ALTERNATE_PORT]->(p:Port) RETURN l.leg_id, p.name;
