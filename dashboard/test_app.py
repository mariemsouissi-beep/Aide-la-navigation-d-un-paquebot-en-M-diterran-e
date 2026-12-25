from streamlit.testing.v1 import AppTest
import os, pandas as pd
import data as D

data = D.load_csv()
graph = D.graph_edges(data, {"test": pd.DataFrame({"leg_id": data["legs"].leg_id})})
assert not graph.empty
assert {"Ship", "Route", "Leg", "Port", "WeatherZone", "Regulation", "WeatherPoint", "Scenario"} <= set(graph.stype) | set(graph.ttype)
assert {"OPERATES", "HAS_LEG", "CROSSES", "APPLIES_TO", "ALTERNATE_PORT", "SETS"} <= set(graph.rel)

secret_names = ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD", "NEO4J_DATABASE")
old_values = {name: os.environ.get(name) for name in secret_names}
os.environ.update({name: "" for name in secret_names})
try:
    at = AppTest.from_file("app.py", default_timeout=120).run()
finally:
    for name, value in old_values.items():
        if value is None: os.environ.pop(name, None)
        else: os.environ[name] = value

assert not at.exception
assert len(at.tabs) == 7
assert not at.sidebar.radio
assert any("Source active : **CSV local**" in c.value for c in at.sidebar.caption)
print("exceptions:", [e.value for e in at.exception]); print("errors:", [e.value for e in at.error]); print("warnings:", [w.value[:90] for w in at.warning])
print("tabs:", len(at.tabs), "metrics:", len(at.metric), "dataframes:", len(at.dataframe))
for m in at.metric[:20]: print(m.label, m.value, m.delta)
