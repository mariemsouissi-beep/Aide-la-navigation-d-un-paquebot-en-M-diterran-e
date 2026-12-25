"""Modele d'optimisation (vitesse par etape) - identique a scripts/optimize_scenarios.py mais parametrable."""
import math, numpy as np, pandas as pd
EU = {"France","Italy","Spain","Greece","Malta","Croatia","Portugal","Germany","Netherlands","Belgium","Slovenia","Cyprus"}

def hav_nm(lat1, lon1, lat2, lon2):
    R = 3440.065; r = math.radians
    x = math.sin(r(lat2-lat1)/2)**2 + math.cos(r(lat1))*math.cos(r(lat2))*math.sin(r(lon2-lon1)/2)**2
    return 2*R*math.asin(math.sqrt(x))

def fuel_rate(v, h, k):           # t/h
    return h + k*v**3

def fuel_leg(v, d, h, k):         # t
    return fuel_rate(v, h, k)*d/v

def v_economic(h, k):             # vitesse qui minimise le carburant par mille : (h/2k)^(1/3)
    return (h/(2*k))**(1/3)

def ets_share(country_a, country_b):
    return 1.0 if (country_a in EU and country_b in EU) else 0.5

def run(legs, ship, p, scenario):
    """legs: DataFrame (distance_nm, available_hours, discomfort_sum_hs2, max_hs_m, pct_pelagos, ets_share)
       p: dict de parametres. Retourne un DataFrame par etape."""
    rows = []
    for _, l in legs.iterrows():
        T, d = l.available_hours, l.distance_nm
        lo = d/(T + p["late_tol"]); hi = min(d/max(T - p["early_tol"], 0.5), ship["max_speed_kn"])
        grid = np.arange(math.ceil(lo*2)/2, hi + 1e-9, 0.5)
        feasible = len(grid) > 0
        if not feasible: grid = np.array([ship["max_speed_kn"]])
        meanhs2 = l.discomfort_sum_hs2/(l.available_hours + 1)
        best = None
        for v in grid:
            hrs = d/v; f = fuel_leg(v, d, p["h"], p["k"]); co2 = f*p["co2_factor"]
            cost = f*p["price_fuel"] + co2*p["price_co2"]*l.ets_share
            disc = meanhs2*hrs
            obj = {"économique": cost, "rapide": hrs, "confortable": cost + p["gamma"]*disc}[scenario]
            if best is None or obj < best[0]: best = (obj, v, hrs, f, co2, cost, disc)
        _, v, hrs, f, co2, cost, disc = best
        pel_txt, pel_ok = "n/a", True
        if l.pct_pelagos > 0:
            frac = l.pct_pelagos/100; t_zone = frac*d/p["v_pelagos"]
            rest = (1-frac)*d/(hrs - t_zone) if hrs > t_zone else 999
            pel_ok = rest <= ship["max_speed_kn"]
            pel_txt = f"ralentir à {p['v_pelagos']:.0f} kn dans la zone, puis {rest:.1f} kn" if pel_ok else f"IMPOSSIBLE ({rest:.0f} kn requis hors zone)"
        rows.append(dict(leg_id=l.leg_id, distance_nm=d, speed_kn=v, hours=hrs, fuel_t=f, co2_t=co2, cost_eur=cost,
                         discomfort=disc, max_hs_m=l.max_hs_m, feasible=feasible, pelagos=pel_txt, pelagos_ok=pel_ok))
    return pd.DataFrame(rows)

def totals(df):
    return dict(distance_nm=df.distance_nm.sum(), hours=df.hours.sum(), fuel_t=df.fuel_t.sum(), co2_t=df.co2_t.sum(),
                cost_eur=df.cost_eur.sum(), discomfort=df.discomfort.sum())
