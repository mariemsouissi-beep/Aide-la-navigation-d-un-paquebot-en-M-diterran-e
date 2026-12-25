"""Récupère la météo marine réelle (Open-Meteo, sans clé) pour chaque port et enregistre weather_ports.csv.
Usage : pip install requests pandas ; python fetch_weather.py
Si l'API est inaccessible, utilise weather_climatology_indicative.csv à la place."""
import requests, pandas as pd
ports = pd.read_csv("ports.csv")
rows = []
for _, p in ports.iterrows():
    r = requests.get("https://marine-api.open-meteo.com/v1/marine", params={
        "latitude": p.lat, "longitude": p.lon, "hourly": "wave_height,wave_period,wave_direction,swell_wave_height",
        "forecast_days": 7, "timezone": "UTC"}, timeout=30).json()
    h = r["hourly"]
    for i, t in enumerate(h["time"]):
        rows.append((p.unlocode, t, h["wave_height"][i], h["wave_period"][i], h["wave_direction"][i], h["swell_wave_height"][i]))
pd.DataFrame(rows, columns=["unlocode","time","wave_height_m","wave_period_s","wave_dir_deg","swell_height_m"]).to_csv("weather_ports.csv", index=False)
print("OK")
