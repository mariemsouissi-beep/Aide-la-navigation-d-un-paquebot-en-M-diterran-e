from streamlit.testing.v1 import AppTest
import pandas as pd
import data as D

data = D.load_csv()
graph = D.graph_edges(data, {"test": pd.DataFrame({"leg_id": data["legs"].leg_id})})
assert not graph.empty
assert {"Ship", "Route", "Leg", "Port", "WeatherZone", "Regulation", "WeatherPoint", "Scenario"} <= set(graph.stype) | set(graph.ttype)
assert {"OPERATES", "HAS_LEG", "CROSSES", "APPLIES_TO", "ALTERNATE_PORT", "SETS"} <= set(graph.rel)

at = AppTest.from_file("app.py", default_timeout=120).run()
assert not at.exception
assert len(at.tabs) == 7
assert at.sidebar.radio[0].value == "CSV local"
print("exceptions:", [e.value for e in at.exception]); print("errors:", [e.value for e in at.error]); print("warnings:", [w.value[:90] for w in at.warning])
print("tabs:", len(at.tabs), "metrics:", len(at.metric), "dataframes:", len(at.dataframe))
for m in at.metric[:20]: print(m.label, m.value, m.delta)
