"""3 scenarios de vitesse par etape (economique / rapide / confortable) sous fenetres horaires.
Modele : F(v)=h+k v^3 (t/h) ; carburant = F(v)*d/v ; CO2 = facteur*carburant ; cout = 750 EUR/t carburant + 80 EUR/t CO2 (hypotheses, poster Tayma).
Fenetre d'arrivee : [A-2h, A+1h] (comme le poster de Rana B.). Depart fixe. Vitesse max = max_speed_kn du navire.
Pelagos : vitesse 14 kn (hypothese) sur la partie de l'etape dans la zone ; on verifie qu'il reste faisable.
Usage : python optimize_scenarios.py   (apres build_data.py)"""
import pandas as pd, numpy as np
D="../data/"
ship=pd.read_csv(D+"ships.csv").iloc[0]; legs=pd.read_csv(D+"legs.csv"); wxl=pd.read_csv(D+"leg_weather_base.csv").set_index("leg_id")
cross=pd.read_csv(D+"leg_crosses_zone.csv"); pel=cross[cross.zone_id=="Z_PEL"].set_index("leg_id").pct_of_leg
PRICE_FUEL,PRICE_CO2,GAMMA,V_PEL=750,80,2000,14
def fuel(v,d): return (ship.hotel_load_t_per_h+ship.k_cubic*v**3)*d/v
rows=[]
for scen in ["economique","rapide","confortable"]:
    for _,l in legs.iterrows():
        T,d=l.available_hours,l.distance_nm
        lo,hi=d/(T+1),min(d/(T-2),ship.max_speed_kn)
        speeds=np.arange(np.ceil(lo*2)/2,hi+1e-9,0.5)
        best=None
        for v in speeds:
            h=d/v; f=fuel(v,d); co2=f*ship.co2_t_per_t_fuel; cost=f*PRICE_FUEL+co2*PRICE_CO2
            meanhs2=wxl.loc[l.leg_id,"discomfort_sum_hs2"]/(wxl.loc[l.leg_id,"hours"]+1); disc=meanhs2*h
            obj={"economique":cost,"rapide":h,"confortable":cost+GAMMA*disc}[scen]
            if best is None or obj<best[0]: best=(obj,v,h,f,co2,cost,disc)
        _,v,h,f,co2,cost,disc=best
        p=pel.get(l.leg_id,0)/100; pel_ok="n/a"
        if p>0:
            rest=(1-p)*d/(h-p*d/V_PEL) if h>p*d/V_PEL else 999
            pel_ok=f"OK (reste {rest:.1f} kn hors zone)" if rest<=ship.max_speed_kn else f"IMPOSSIBLE ({rest:.1f} kn requis hors zone)"
        rows.append((scen,l.leg_id,d,v,h,f,co2,cost,disc,wxl.loc[l.leg_id,"max_hs_m"],pel_ok))
r=pd.DataFrame(rows,columns=["scenario","leg_id","distance_nm","speed_kn","hours","fuel_t","co2_t","cost_eur","discomfort_hs2h","max_hs_m","pelagos_check"])
s=r.groupby("scenario").agg(distance_nm=("distance_nm","sum"),hours=("hours","sum"),fuel_t=("fuel_t","sum"),co2_t=("co2_t","sum"),cost_eur=("cost_eur","sum"),discomfort_hs2h=("discomfort_hs2h","sum"),max_hs_m=("max_hs_m","max")).round(1).reset_index()
r.round({"speed_kn":1,"hours":1,"fuel_t":1,"co2_t":1,"cost_eur":0,"discomfort_hs2h":2}).to_csv(D+"scenarios_results.csv",index=False)
s.to_csv(D+"scenarios_summary.csv",index=False); print(s.to_string()); print(r[r.scenario=="economique"][["leg_id","speed_kn","hours","pelagos_check"]].to_string())
