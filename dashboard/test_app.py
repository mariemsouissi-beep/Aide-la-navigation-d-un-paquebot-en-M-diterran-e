from streamlit.testing.v1 import AppTest
import os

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
assert any("Neo4j est obligatoire" in e.value for e in at.error)
print("exceptions:", [e.value for e in at.exception]); print("errors:", [e.value for e in at.error]); print("warnings:", [w.value[:90] for w in at.warning])
