"""Construit tous les CSV du projet a partir des sources reelles (WPI NGA, Open-Meteo Marine) + circuit MSC World Europa.
Usage : python build_data.py   (depuis le dossier scripts/)  -- pip install pandas searoute"""
import pandas as pd, numpy as np, io, math, searoute as sr
from datetime import datetime, timedelta
OUT="../data/"
# ---------------- PORTS (WPI reel) ----------------
wpi=pd.read_csv("_wpi_source.csv")
sel={"FR MRS":("Marseille","circuit"),"IT GOA":("Genoa","circuit"),"IT CVV":("Civitavecchia","circuit"),
     "IT MSN":("Messina","circuit"),"ES BCN":("Barcelona","circuit"),
     "IT LIV":("Livorno","alternate"),"IT NAP":("Naples","alternate"),"IT PMO":("Palermo","alternate"),"ES PMI":("Palma de Mallorca","alternate")}
s=wpi[wpi["UN/LOCODE"].isin(sel)].copy()
ports=pd.DataFrame({"unlocode":s["UN/LOCODE"].str.replace(" ",""),"name":s["UN/LOCODE"].map(lambda c:sel[c][0]),
  "role":s["UN/LOCODE"].map(lambda c:sel[c][1]),"country":s["Country Code"],"lat":s["Latitude"],"lon":s["Longitude"],
  "channel_depth_m":s["Channel Depth (m)"],"cargo_pier_depth_m":s["Cargo Pier Depth (m)"],
  "harbor_size":s["Harbor Size"],"shelter":s["Shelter Afforded"],"pilotage_compulsory":s["Pilotage - Compulsory"],
  "wpi_number":s["World Port Index Number"].astype(int)})
ports["depth_ref_m"]=ports[["channel_depth_m","cargo_pier_depth_m"]].max(axis=1)
ports["source"]="NGA World Port Index (Pub 150)"
ports=ports.sort_values(["role","name"],ascending=[True,True]).reset_index(drop=True)
ports.to_csv(OUT+"ports.csv",index=False)
P=ports.set_index("unlocode")

# ---------------- NAVIRE ----------------
pd.DataFrame([dict(ship_id="MSC-WORLD",name="MSC World (navire type)",operator="MSC Cruises",class_="World",gross_tonnage=215863,
  loa_m=333,beam_m=47,height_m=77,max_speed_kn=23,service_speed_kn=20,passengers_max=6762,crew=2138,cabins=2626,
  draft_m=8.8,fuel_type="LNG (dual-fuel)",hotel_load_t_per_h=3.5,k_cubic=0.000875,co2_t_per_t_fuel=2.75,
  source_reel="Fiche MSC (capture d'ecran): passagers, equipage, cabines, vitesse max, dimensions, tonnage",
  hypotheses="draft_m, hotel_load_t_per_h, k_cubic (repris du poster Rana B.), co2_t_per_t_fuel (facteur OMI LNG), vitesse de service")
 ]).rename(columns={"class_":"class"}).to_csv(OUT+"ships.csv",index=False)

# ---------------- ZONES ----------------
zones=[("Z_GOL","Golfe du Lion",41.5,43.8,2.5,6.0,"weather","Mistral/Tramontane"),
("Z_LIG","Mer Ligure",43.0,44.5,6.5,10.0,"weather","Depressions du golfe de Genes"),
("Z_TYR","Mer Tyrrhenienne",38.5,42.5,10.0,16.0,"weather","Mer moyenne, coups de vent en hiver"),
("Z_SIC","Detroit de Sicile",34.5,38.0,9.5,14.5,"weather","Houle et courants"),
("Z_BAL","Baleares / Med occidentale",38.0,41.5,0.5,5.0,"weather","Mer ouverte"),
("Z_SAR","Ouest Sardaigne",38.5,41.5,5.0,10.0,"weather","Mer ouverte a l'ouest de la Sardaigne"),
("Z_ION","Mer Ionienne",35.5,40.0,15.0,21.5,"weather","Houle d'ouest"),
("Z_PEL","Sanctuaire Pelagos",42.5,44.2,6.0,10.0,"regulatory","Protection des mammiferes marins"),
("Z_MED","Mediterranee (ECA SOx)",30.0,46.0,-5.5,36.0,"regulatory","Zone de controle des emissions de SOx")]
zdf=pd.DataFrame(zones,columns=["zone_id","name","lat_min","lat_max","lon_min","lon_max","type","description"]); zdf.to_csv(OUT+"zones.csv",index=False)

# ---------------- REGLEMENTATIONS ----------------
regs=[("R_MARPOL_VI_GLOBAL","MARPOL Annexe VI - soufre mondial","IMO","international","Soufre <= 0,50 % m/m hors ECA (depuis 2020)","sulphur_max_pct",0.50,"global"),
("R_MED_ECA","Zone ECA Mediterranee (SOx)","IMO","international","Soufre <= 0,10 % m/m en Mediterranee depuis le 1er mai 2025","sulphur_max_pct",0.10,"Z_MED"),
("R_EU_ETS","EU ETS maritime - entre ports UE","UE","regional","100 % des emissions de CO2 entre deux ports de l'UE (2026)","ets_share_pct",100,"Z_MED"),
("R_EU_ETS_NONEU","EU ETS maritime - port hors UE","UE","regional","50 % des emissions pour les etapes vers/depuis un port hors UE","ets_share_pct",50,"Z_MED"),
("R_FUELEU","FuelEU Maritime","UE","regional","Reduction d'intensite GES : -2 % (2025), -6 % (2030)","ghg_intensity_cut_pct_2025",2,"Z_MED"),
("R_SHORE_POWER","Branchement electrique a quai (UE)","UE","regional","Navires a passagers > 5000 GT: branchement a quai dans les ports TEN-T a partir de 2030","year",2030,"ports"),
("R_PELAGOS","Sanctuaire Pelagos - vitesse reduite","Accord Pelagos","regional","Vitesse reduite recommandee (valeur 14 kn = HYPOTHESE de modelisation)","speed_max_kn",14,"Z_PEL"),
("R_COLREG","COLREG","IMO","international","Reglement international pour prevenir les abordages","n/a",0,"global"),
("R_SOLAS","SOLAS","IMO","international","Securite de la vie humaine en mer","n/a",0,"global"),
("R_PORT_SPEED","Vitesse en approche portuaire (hypothese)","Autorites portuaires","local","Vitesse limitee en approche des ports (10 kn = HYPOTHESE)","speed_max_kn",10,"ports")]
pd.DataFrame(regs,columns=["reg_id","name","authority","level","description","param","value","applies_to"]).to_csv(OUT+"regulations.csv",index=False)

# ---------------- CIRCUIT (MSC World Europa, 7 nuits, depart Marseille) ----------------
# Source: fiche Logitravel "Italie, Espagne" (MSC World Europa). Jour 1 suppose = 2026-12-01 (aligne sur la semaine meteo). Heures locales CET.
D=lambda d,h:datetime(2026,12,d)+timedelta(hours=h)
stops=[(1,"FRMRS",None,D(1,18)),(2,"ITGOA",D(2,8),D(2,16)),(3,"ITCVV",D(3,7),D(3,18)),
       (4,"ITMSN",D(4,11),D(4,19)),(5,"ESBCN",D(6,8),D(6,18)),(6,"FRMRS",D(7,7),None)]
sdf=pd.DataFrame([(("ITIN_MSC_WE_7N"),i,p,a,d) for i,p,a,d in stops],columns=["route_id","seq","unlocode","arrival_local","departure_local"])
sdf["note"]=["Embarquement","","","","Jour 5 = en mer entre Messine et Barcelone","Debarquement"]
sdf.to_csv(OUT+"itinerary_stops.csv",index=False)

def hav(a,b,c,d):
    R=3440.065; p=math.radians
    x=math.sin(p(c-a)/2)**2+math.cos(p(a))*math.cos(p(c))*math.sin(p(d-b)/2)**2
    return 2*R*math.asin(math.sqrt(x))
legs=[];wps=[];cross=[];legwp={}
inz=lambda la,lo,z: z[2]<=la<=z[3] and z[4]<=lo<=z[5]
for i in range(len(stops)-1):
    a,b=stops[i],stops[i+1]; pa,pb=P.loc[a[1]],P.loc[b[1]]
    r=sr.searoute([pa.lon,pa.lat],[pb.lon,pb.lat],units="naut"); coords=r["geometry"]["coordinates"]
    dist=r["properties"]["length"]; lid=f"L{i+1}_{a[1]}_{b[1]}"
    hrs=(b[2]-a[3]).total_seconds()/3600
    legs.append((lid,"ITIN_MSC_WE_7N",i+1,a[1],b[1],round(dist,1),a[3],b[2],hrs,round(dist/hrs,2)))
    legwp[lid]=coords
    for k,(lo,la) in enumerate(coords): wps.append((lid,k,round(la,4),round(lo,4)))
    dense=[]
    for k in range(len(coords)-1):
        for t in range(20): f=t/20; dense.append((coords[k][1]+(coords[k+1][1]-coords[k][1])*f,coords[k][0]+(coords[k+1][0]-coords[k][0])*f))
    dense.append((coords[-1][1],coords[-1][0]))
    for z in zones:
        if z[0]=="Z_MED": continue
        n=sum(inz(la,lo,z) for la,lo in dense)
        if n: cross.append((lid,z[0],round(100*n/len(dense),1)))
    cross.append((lid,"Z_MED",100.0))
ldf=pd.DataFrame(legs,columns=["leg_id","route_id","seq","from_unlocode","to_unlocode","distance_nm","departure_local","arrival_local","available_hours","min_speed_kn_required"])
ldf.to_csv(OUT+"legs.csv",index=False)
pd.DataFrame(wps,columns=["leg_id","seq","lat","lon"]).to_csv(OUT+"leg_waypoints.csv",index=False)
cdf=pd.DataFrame(cross,columns=["leg_id","zone_id","pct_of_leg"]); cdf.to_csv(OUT+"leg_crosses_zone.csv",index=False)
pd.DataFrame([("ITIN_MSC_WE_7N","MSC World Europa - Mediterranee occidentale 7 nuits (depart Marseille)","MSC-WORLD")],
  columns=["route_id","name","ship_id"]).to_csv(OUT+"routes.csv",index=False)
pd.DataFrame([("FRMRS","ESBCN"),("ITGOA","ITLIV"),("ITCVV","ITNAP"),("ITMSN","ITPMO"),("ESBCN","ESPMI")],
  columns=["unlocode","alternate_unlocode"]).to_csv(OUT+"alternate_ports.csv",index=False)

# ---------------- METEO (Open-Meteo Marine, reel) ----------------
txt=open("_openmeteo_source.csv",encoding="utf-8").read().split("\n\n")
loc=pd.read_csv(io.StringIO(txt[0])); wx=pd.read_csv(io.StringIO(txt[1]))
names={0:("Marseille (maille marine)","port","FRMRS","Z_GOL"),1:("Genes","port","ITGOA","Z_LIG"),2:("Civitavecchia (maille marine)","port","ITCVV","Z_TYR"),
       3:("Messine","port","ITMSN","Z_ION"),4:("Barcelone","port","ESBCN","Z_BAL"),5:("Golfe du Lion (large)","offshore","","Z_GOL"),
       6:("Mer Tyrrhenienne (large)","offshore","","Z_TYR"),7:("Ouest Sardaigne (large)","offshore","","Z_SAR"),8:("Canal de Sicile (large)","offshore","","Z_SIC")}
wx=wx.rename(columns={"wave_height (m)":"hs_m","wave_period (s)":"period_s","swell_wave_height (m)":"swell_m","wind_wave_height (m)":"windwave_m",
   "ocean_current_velocity (km/h)":"current_kmh","ocean_current_direction (°)":"current_dir_deg","location_id":"point_id","time":"time_utc"})
has=wx.groupby("point_id").hs_m.count()
cur=wx.groupby("point_id").current_kmh.count()
wp=pd.DataFrame([(i,)+names[i]+(float(loc.latitude[i]),float(loc.longitude[i]),bool(has[i]>0),bool(cur[i]>0)) for i in range(len(loc))],
  columns=["point_id","name","role","nearest_port","zone_id","lat","lon","has_waves","has_current"])
wp.to_csv(OUT+"weather_points.csv",index=False)
wx[wx.hs_m.notna()].to_csv(OUT+"weather_hourly.csv",index=False)

# ---------------- METEO PAR ETAPE (navire a vitesse constante dans la fenetre horaire) ----------------
W=wx[wx.hs_m.notna()].copy(); W["t"]=pd.to_datetime(W.time_utc)
valid=wp[wp.has_waves]
def hs_at(point,t):
    sub=W[W.point_id==point].set_index("t").hs_m
    return float(sub.iloc[sub.index.get_indexer([t.replace(minute=0,second=0)],method="nearest")[0]])
rows=[]
for _,l in ldf.iterrows():
    coords=legwp[l.leg_id]; cum=[0]
    for k in range(1,len(coords)): cum.append(cum[-1]+hav(coords[k-1][1],coords[k-1][0],coords[k][1],coords[k][0]))
    tot=cum[-1]; t0=pd.Timestamp(l.departure_local)-pd.Timedelta(hours=1); hrs=int(round(l.available_hours)); hsv=[]
    for h in range(hrs+1):
        pos=tot*h/hrs; k=max(1,next((j for j in range(1,len(cum)) if cum[j]>=pos),len(cum)-1)); f=(pos-cum[k-1])/max(cum[k]-cum[k-1],1e-9)
        la=coords[k-1][1]+(coords[k][1]-coords[k-1][1])*f; lo=coords[k-1][0]+(coords[k][0]-coords[k-1][0])*f
        nid=int(min(valid.itertuples(),key=lambda v:hav(la,lo,v.lat,v.lon)).point_id)
        hsv.append(hs_at(nid,t0+pd.Timedelta(hours=h)))
    hsv=np.array(hsv)
    rows.append((l.leg_id,str(t0),hrs,round(hsv.mean(),2),round(hsv.max(),2),round((hsv**2).sum(),2),int((hsv>2.5).sum())))
pd.DataFrame(rows,columns=["leg_id","departure_utc","hours","mean_hs_m","max_hs_m","discomfort_sum_hs2","hours_above_2_5m"]).to_csv(OUT+"leg_weather_base.csv",index=False)
print(ldf[["leg_id","distance_nm","available_hours","min_speed_kn_required"]]); print(pd.read_csv(OUT+"leg_weather_base.csv"))
