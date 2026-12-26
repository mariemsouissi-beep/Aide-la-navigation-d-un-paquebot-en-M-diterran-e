"""Tableau de bord d'aide a la navigation - MSC World (Neo4j + recherche operationnelle).
Lancer :  pip install -r requirements.txt  puis  streamlit run app.py"""
import importlib, os, numpy as np, pandas as pd, plotly.graph_objects as go, plotly.express as px, streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError
import data as D, model as M

st.set_page_config(page_title="Aide à la navigation – MSC World", page_icon="🚢", layout="wide")

def setting(name, default=""):
    value = os.getenv(name)
    if value is not None:
        return value
    try:
        return st.secrets.get(name, default)
    except StreamlitSecretNotFoundError:
        return default

NEO4J_SETTINGS = {
    "uri": setting("NEO4J_URI"),
    "user": setting("NEO4J_USER"),
    "password": setting("NEO4J_PASSWORD"),
    "database": setting("NEO4J_DATABASE"),
}
SERVER_NEO4J_CONFIGURED = all(NEO4J_SETTINGS[key] for key in ("uri", "user", "password"))
NEO4J_CACHE_VERSION = "waypoint-graph-v1"
if any(NEO4J_SETTINGS.values()) and not SERVER_NEO4J_CONFIGURED:
    st.error("Configuration Neo4j serveur incomplète : définissez NEO4J_URI, NEO4J_USER et NEO4J_PASSWORD.")
    st.stop()
if not SERVER_NEO4J_CONFIGURED:
    st.error("Neo4j est obligatoire. Configurez NEO4J_URI, NEO4J_USER et NEO4J_PASSWORD dans dashboard/.streamlit/secrets.toml.")
    st.stop()

def show(fig):
    try: st.plotly_chart(fig, width="stretch")
    except TypeError: st.plotly_chart(fig, use_container_width=True)
def table(df, **kw):
    try: st.dataframe(df, width="stretch", hide_index=True, **kw)
    except TypeError: st.dataframe(df, use_container_width=True, hide_index=True, **kw)
fr = lambda x, d=1: f"{x:,.{d}f}".replace(",", " ").replace(".", ",")
NAMES = {"FRMRS":"Marseille","ITGOA":"Gênes","ITCVV":"Civitavecchia","ITMSN":"Messine","ESBCN":"Barcelone","ITLIV":"Livourne","ITNAP":"Naples","ITPMO":"Palerme","ESPMI":"Palma"}

# ---------------- Barre laterale ----------------
@st.cache_data(show_spinner="Chargement des données Neo4j…")
def get_data(uri, usr, pwd, db, cache_version):
    return D.load_neo4j(uri, usr, pwd, db or None)

st.sidebar.title("🚢 Paramètres")
uri, usr, pwd, db = (NEO4J_SETTINGS[key] for key in ("uri", "user", "password", "database"))
st.sidebar.caption("Connexion Neo4j sécurisée côté serveur.")
if st.sidebar.button("🔄 Recharger depuis Neo4j"): get_data.clear()
try:
    data = get_data(uri, usr, pwd, db, NEO4J_CACHE_VERSION)
    if "graph" not in data:
        importlib.reload(D)
        get_data.clear()
        data = get_data(uri, usr, pwd, db, NEO4J_CACHE_VERSION)
except Exception as e:
    st.error(f"Connexion Neo4j impossible ({type(e).__name__}: {str(e)[:160]}). Vérifiez l'URI, les identifiants serveur et l'accès réseau à la base.")
    st.stop()
if "graph" not in data:
    st.error("Le module Neo4j chargé ne renvoie pas le graphe. Vérifiez que dashboard/app.py et dashboard/data.py sont déployés depuis le même commit, puis redémarrez l'application.")
    st.stop()
if not {"leg_id", "seq", "lat", "lon"}.issubset(data["waypoints"].columns):
    data["waypoints"] = pd.DataFrame(columns=["leg_id", "seq", "lat", "lon"])
st.sidebar.caption(f"Source active : **{data['source']}**")

st.sidebar.subheader("Modèle de consommation")
h = st.sidebar.number_input("Charge hôtelière h (t/h)", 0.0, 10.0, 3.5, 0.1)
k = st.sidebar.number_input("Coefficient k (×10⁻⁴)", 1.0, 20.0, 8.75, 0.05)*1e-4
co2f = st.sidebar.number_input("CO₂ par tonne de carburant", 2.0, 4.0, 2.75, 0.01, help="2,75 GNL ; 3,206 MGO")
st.sidebar.subheader("Coûts et confort")
pf = st.sidebar.number_input("Carburant (€/t)", 100, 2000, 750, 25); pc = st.sidebar.number_input("CO₂ ETS (€/t)", 0, 300, 80, 5)
gamma = st.sidebar.number_input("γ – poids de l'inconfort (€ par unité)", 0, 20000, 2000, 250)
st.sidebar.subheader("Contraintes")
early = st.sidebar.slider("Arrivée en avance tolérée (h)", 0.0, 4.0, 2.0, 0.5); late = st.sidebar.slider("Arrivée en retard tolérée (h)", 0.0, 4.0, 1.0, 0.5)
vpel = st.sidebar.slider("Vitesse dans Pelagos (kn, hypothèse)", 8, 20, 14); margin = st.sidebar.slider("Marge de profondeur (× tirant d'eau)", 1.0, 1.3, 1.1, 0.01)
P = dict(h=h, k=k, co2_factor=co2f, price_fuel=pf, price_co2=pc, gamma=gamma, early_tol=early, late_tol=late, v_pelagos=vpel)

ship = data["ship"].iloc[0].to_dict(); ports = data["ports"].set_index("unlocode"); legs0 = data["legs"].sort_values("leg_id").reset_index(drop=True)
cz = data["crosses"]; zones = data["zones"].set_index("zone_id")
legs0["label"] = legs0.from_unlocode.map(NAMES) + " → " + legs0.to_unlocode.map(NAMES)
legs0["pct_pelagos"] = legs0.leg_id.map(cz[cz.zone_id == "Z_PEL"].set_index("leg_id").pct_of_leg).fillna(0)
legs0["ets_share"] = [M.ets_share(ports.loc[a, "country"], ports.loc[b, "country"]) for a, b in zip(legs0.from_unlocode, legs0.to_unlocode)]
legs0["gc_nm"] = [M.hav_nm(ports.loc[a,"lat"], ports.loc[a,"lon"], ports.loc[b,"lat"], ports.loc[b,"lon"]) for a, b in zip(legs0.from_unlocode, legs0.to_unlocode)]

st.title("Aide à la navigation d'un paquebot en Méditerranée")
photo_col = st.columns([1, 2, 1])[1]
with photo_col:
    ship_photo = os.path.join(os.path.dirname(__file__), "assets", "msc-world-europa.jpg")
    try:
        st.image(ship_photo, caption="MSC World Europa", width="stretch")
    except TypeError:
        st.image(ship_photo, caption="MSC World Europa", use_container_width=True)
    st.caption("Photo : [CruisePanda](https://cruisepanda.com/)")
st.caption(f"**{ship['name']}** · circuit 7 nuits Marseille → Gênes → Civitavecchia → Messine → Barcelone → Marseille · semaine météo 1–7 déc. 2026")

tabs = st.tabs(["ℹ️ Présentation", "1 · Navire & ports", "2 · Étapes & distances", "3 · Circuit & météo", "4 · Contraintes & alertes", "5 · Scénarios", "6 · Sensibilité", "7 · Graphe interactif"])

with tabs[0]:
    st.subheader("Problématique")
    st.markdown(
        "Comment planifier les vitesses de navigation sur chaque étape d’une croisière "
        "méditerranéenne afin de concilier durée, consommation de carburant, coût, émissions "
        "de CO₂ et confort, tout en tenant compte de la météo, des contraintes portuaires "
        "et des réglementations maritimes ?"
    )
    st.subheader("Résumé d’accueil")
    st.markdown(
        f"Ce tableau de bord étudie le circuit de sept nuits **Marseille → Gênes → "
        f"Civitavecchia → Messine → Barcelone → Marseille** pour le navire **{ship['name']}**. "
        "Le graphe Neo4j relie le navire, les ports, les étapes, les points de route, "
        "les observations météo et les contraintes réglementaires. Trois stratégies "
        "— économique, rapide et confortable — sont comparées selon la durée, le carburant, "
        "le coût, les émissions de CO₂ et l’inconfort. La carte, les alertes et l’analyse "
        "de sensibilité aident à comprendre les compromis de chaque scénario."
    )
    st.info(
        "Outil d’aide à la décision à visée académique : les résultats dépendent des données "
        "et des hypothèses du modèle et ne constituent pas une recommandation de navigation réelle."
    )

# ---------------- 1 Navire & ports ----------------
with tabs[1]:
    c = st.columns(6)
    c[0].metric("Passagers", fr(ship["passengers_max"], 0)); c[1].metric("Équipage", fr(ship["crew"], 0)); c[2].metric("Cabines", fr(ship["cabins"], 0))
    c[3].metric("Tonnage brut", fr(ship["gross_tonnage"], 0)+" GT"); c[4].metric("Vitesse max.", f"{ship['max_speed_kn']:.0f} kn"); c[5].metric("L / l / h", f"{ship['loa_m']:.0f} / {ship['beam_m']:.0f} / {ship['height_m']:.0f} m")
    st.info(f"Tirant d'eau **{ship['draft_m']} m**, charge hôtelière, k et facteur CO₂ = **hypothèses** (fiche MSC : passagers, équipage, cabines, vitesse, dimensions, tonnage).")
    pt = ports.reset_index()[["name","role","country","depth_ref_m","channel_depth_m","cargo_pier_depth_m","harbor_size","shelter","pilotage_compulsory"]].copy()
    pt["profondeur requise (m)"] = round(ship["draft_m"]*margin, 1)
    pt["compatible"] = np.where(pt.depth_ref_m >= ship["draft_m"]*margin, "✅ oui", "❌ non")
    st.subheader("Ports compatibles avec le navire"); table(pt.rename(columns={"name":"port","role":"rôle","country":"pays","depth_ref_m":"profondeur réf. (m)","channel_depth_m":"chenal (m)","cargo_pier_depth_m":"quai (m)","harbor_size":"taille","shelter":"abri","pilotage_compulsory":"pilotage obligatoire"}))
    st.caption("Source : NGA World Port Index. Profondeur de référence = max(chenal, quai). Les colonnes « longueur / tirant d'eau max. » du WPI sont vides pour ces ports.")

# ---------------- 2 Etapes & distances ----------------
with tabs[2]:
    st.subheader("Étapes du circuit")
    st.write("Les distances viennent de `searoute` (réseau maritime simplifié). **Elles peuvent être modifiées ici** : le modèle est recalculé avec vos valeurs.")
    ed = legs0[["label","distance_nm","gc_nm","available_hours","min_speed_kn_required","pct_pelagos"]].copy()
    ed["ratio searoute / orthodromie"] = (ed.distance_nm/ed.gc_nm).round(2)
    edited = st.data_editor(ed.rename(columns={"label":"étape","distance_nm":"distance (nm)","gc_nm":"orthodromie (nm)","available_hours":"fenêtre (h)","min_speed_kn_required":"v min. (kn)","pct_pelagos":"% en Pelagos"}),
        disabled=["étape","orthodromie (nm)","fenêtre (h)","v min. (kn)","% en Pelagos","ratio searoute / orthodromie"], hide_index=True, key="dist")
    legs0["distance_nm"] = edited["distance (nm)"].values
    legs0["min_speed_kn_required"] = (legs0.distance_nm/legs0.available_hours).round(2)
    worst = (legs0.distance_nm/legs0.gc_nm).idxmax()
    if (legs0.distance_nm/legs0.gc_nm).max() > 1.2:
        st.warning(f"⚠️ **{legs0.label[worst]}** : searoute donne {legs0.distance_nm[worst]:.0f} nm pour {legs0.gc_nm[worst]:.0f} nm en ligne droite (×{legs0.distance_nm[worst]/legs0.gc_nm[worst]:.2f}). Le détour est suspect : vérifiez la distance (carte marine, site de la compagnie) car elle fixe la vitesse minimale requise.")

# ---------------- données dérivées ----------------
legs = legs0.copy()
res = {s: M.run(legs, ship, P, s) for s in ["économique", "rapide", "confortable"]}
tot = pd.DataFrame({s: M.totals(r) for s, r in res.items()}).T

# ---------------- 3 Circuit & météo ----------------
with tabs[3]:
    wp = data["waypoints"]; fig = go.Figure()
    if wp.empty:
        st.warning("Les points de tracé ne sont pas encore importés dans Neo4j. Réimportez la base avec le script Python et l'option --reset.")
    for _, l in legs.iterrows():
        w = wp[wp.leg_id == l.leg_id].sort_values("seq"); hs = l.max_hs_m
        fig.add_trace(go.Scattergeo(lon=w.lon, lat=w.lat, mode="lines", line=dict(width=4, color=px.colors.sample_colorscale("YlOrRd", [min(hs/3, 1)])[0]),
                                    name=l.label, hovertext=f"{l.label}<br>{l.distance_nm:.0f} nm · vague max {hs:.2f} m", hoverinfo="text"))
    cp = ports[ports.role == "circuit"]
    fig.add_trace(go.Scattergeo(lon=cp.lon, lat=cp.lat, mode="markers+text", text=cp["name"], textposition="top right", marker=dict(size=11, color="#0b3d91"), name="Escales"))
    off = data["wpoints"][data["wpoints"].role == "offshore"]
    fig.add_trace(go.Scattergeo(lon=off.lon, lat=off.lat, mode="markers", marker=dict(size=8, symbol="diamond", color="#2e9d4a"), text=off["name"], name="Points météo (large)"))
    fig.update_geos(resolution=50, showcoastlines=True, showland=True, landcolor="#efe9dc", oceancolor="#dbeaf5", showocean=True, lataxis_range=[35, 46], lonaxis_range=[-1, 19], projection_type="mercator")
    fig.update_layout(height=520, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h")); show(fig)
    st.caption("Couleur des étapes : vague maximale rencontrée (échelle jaune → rouge jusqu'à 3 m).")
    wx = data["wx"].copy(); wx["time"] = pd.to_datetime(wx.time_utc.str.replace("Z", "", regex=False)); wx = wx.merge(data["wpoints"][["point_id","name"]], on="point_id")
    f2 = px.line(wx, x="time", y="hs_m", color="name", labels={"hs_m":"Hauteur des vagues (m)","time":"Heure (UTC)","name":"Point"})
    f2.add_hline(y=2.5, line_dash="dash", annotation_text="seuil de confort 2,5 m"); f2.add_hline(y=5, line_dash="dot", line_color="red", annotation_text="limite de sécurité 5 m")
    f2.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0), yaxis_range=[0, 5.5]); show(f2)
    c = st.columns(3); c[0].metric("Vague max. (tous points)", f"{wx.hs_m.max():.2f} m"); c[1].metric("Vague moyenne", f"{wx.hs_m.mean():.2f} m"); c[2].metric("Heures > 2,5 m", f"{int((wx.hs_m > 2.5).sum())}")
    st.caption("Marseille et Civitavecchia n'ont pas de vagues dans la maille marine : les étapes proches utilisent le point valide le plus proche.")

# ---------------- 4 Contraintes & alertes ----------------
with tabs[4]:
    regs = data["regs"]; cons = cz.merge(zones.reset_index()[["zone_id","name"]], on="zone_id").merge(regs[["reg_id","name","param","value","applies_to"]].rename(columns={"name":"regle"}), left_on="zone_id", right_on="applies_to")
    cons = cons.merge(legs[["leg_id","label"]], on="leg_id")
    st.subheader("Contraintes réglementaires par étape (requête Cypher CROSSES → APPLIES_TO)")
    agg = cons.groupby("label").agg(zones=("name", lambda x: ", ".join(sorted(set(x)))), regles=("regle", lambda x: ", ".join(sorted(set(x))))).reset_index()
    table(agg.rename(columns={"label":"étape","regles":"règles applicables"}))
    if data["source"] == "Neo4j" and not data["cypher_constraints"].empty:
        cc = data["cypher_constraints"].copy(); cc["zones"] = cc.zones.apply(lambda x: ", ".join(x)); cc["regles"] = cc.regles.apply(lambda x: ", ".join(x))
        st.markdown("**Résultat de la requête Cypher exécutée dans Neo4j :**"); table(cc)
    st.subheader("Alertes")
    ecoR = res["économique"].set_index("leg_id"); alerts = []
    for _, l in legs.iterrows():
        r = ecoR.loc[l.leg_id]
        if not r.feasible: alerts.append(("🔴", f"{l.label} : horaire infaisable avec la vitesse max. du navire."))
        elif l.min_speed_kn_required > 0.9*ship["max_speed_kn"]: alerts.append(("🟠", f"{l.label} : vitesse requise {l.min_speed_kn_required:.1f} kn, proche du maximum ({ship['max_speed_kn']:.0f} kn)."))
        if l.pct_pelagos > 0 and l.min_speed_kn_required > vpel: alerts.append(("🟠" if r.pelagos_ok else "🔴", f"{l.label} : {l.pct_pelagos:.0f} % de l'étape dans Pelagos (limite {vpel} kn) alors que {l.min_speed_kn_required:.1f} kn sont requis en moyenne → {r.pelagos}."))
        if l.max_hs_m > 5: alerts.append(("🔴", f"{l.label} : vagues {l.max_hs_m:.1f} m > limite de sécurité."))
        elif l.max_hs_m > 2.5: alerts.append(("🟠", f"{l.label} : vagues {l.max_hs_m:.1f} m > seuil de confort."))
        if l.ets_share < 1: alerts.append(("🟠", f"{l.label} : port hors UE, EU ETS à 50 %."))
    for _, p_ in ports[ports.role == "circuit"].iterrows():
        if p_.depth_ref_m < ship["draft_m"]*margin: alerts.append(("🔴", f"Port {p_['name']} : profondeur {p_.depth_ref_m} m < {ship['draft_m']*margin:.1f} m requis."))
    alerts.append(("ℹ️", "Soufre : 0,50 % (mondial) et 0,10 % (ECA Méditerranée) se superposent → retenir 0,10 %."))
    if not any(a[0] in "🔴🟠" for a in alerts[:-1]): alerts.insert(0, ("🟢", "Aucune alerte de sécurité ou de confort sur cette semaine."))
    for ico, msg in alerts: st.write(f"{ico} {msg}")

# ---------------- 5 Scénarios ----------------
with tabs[5]:
    sel = st.radio("Scénario affiché", ["économique", "rapide", "confortable"], horizontal=True)
    t, e = tot.loc[sel], tot.loc["économique"]
    c = st.columns(5); c[0].metric("Durée", f"{fr(t.hours)} h", f"{t.hours-e.hours:+.1f} h" if sel != "économique" else None, delta_color="off")
    c[1].metric("Carburant", f"{fr(t.fuel_t,0)} t", f"{(t.fuel_t/e.fuel_t-1)*100:+.1f} %" if sel != "économique" else None, delta_color="inverse")
    c[2].metric("CO₂", f"{fr(t.co2_t,0)} t", f"{(t.co2_t/e.co2_t-1)*100:+.1f} %" if sel != "économique" else None, delta_color="inverse")
    c[3].metric("Coût", f"{fr(t.cost_eur/1000,0)} k€", f"{(t.cost_eur/e.cost_eur-1)*100:+.1f} %" if sel != "économique" else None, delta_color="inverse")
    c[4].metric("Inconfort", fr(t.discomfort), f"{t.discomfort-e.discomfort:+.1f}" if sel != "économique" else None, delta_color="inverse")
    r = res[sel].merge(legs[["leg_id","label"]], on="leg_id")
    table(r[["label","distance_nm","speed_kn","hours","fuel_t","co2_t","cost_eur","discomfort","max_hs_m","pelagos"]].rename(columns={"label":"étape","distance_nm":"nm","speed_kn":"v (kn)","hours":"h","fuel_t":"carburant (t)","co2_t":"CO₂ (t)","cost_eur":"coût (€)","discomfort":"inconfort","max_hs_m":"vague max (m)"}).round(1))
    cmp_ = tot.reset_index().rename(columns={"index":"scénario"}); cols = st.columns(4)
    for col, (y, ttl) in zip(cols, [("hours","Durée (h)"),("fuel_t","Carburant (t)"),("cost_eur","Coût (€)"),("discomfort","Inconfort")]):
        f = px.bar(cmp_, x="scénario", y=y, color="scénario", title=ttl); f.update_layout(showlegend=False, height=300, margin=dict(l=0, r=0, t=40, b=0), yaxis_title=None, xaxis_title=None)
        if y != "discomfort": f.update_yaxes(range=[cmp_[y].min()*0.9, cmp_[y].max()*1.03])
        with col: show(f)
    st.caption("Les axes des barres ne partent pas de zéro pour rendre visibles des écarts de quelques %.")
    st.subheader("Vitesse choisie par étape et par scénario")
    allr = pd.concat([res[s].assign(scénario=s) for s in res]).merge(legs[["leg_id","label"]], on="leg_id")
    f = px.bar(allr, x="label", y="speed_kn", color="scénario", barmode="group", labels={"speed_kn":"Vitesse (kn)","label":""}); f.add_hline(y=M.v_economic(h, k), line_dash="dot", annotation_text=f"v* = {M.v_economic(h,k):.1f} kn (minimum de carburant par mille)"); f.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0)); show(f)

# ---------------- 6 Sensibilité ----------------
with tabs[6]:
    st.subheader("Consommation en fonction de la vitesse")
    v = np.arange(8, ship["max_speed_kn"]+0.01, 0.5); fr_ = M.fuel_rate(v, h, k)
    fa = go.Figure(); fa.add_trace(go.Scatter(x=v, y=fr_, name="Carburant (t/h)")); fa.add_trace(go.Scatter(x=v, y=fr_/v*10, name="Carburant pour 10 nm (t)", yaxis="y2"))
    fa.add_trace(go.Scatter(x=v, y=np.full_like(v, h), name="Charge hôtelière", line=dict(dash="dot")))
    fa.add_vline(x=M.v_economic(h, k), line_dash="dash", annotation_text=f"v* = {M.v_economic(h,k):.1f} kn")
    for _, l in legs.iterrows(): fa.add_vline(x=l.min_speed_kn_required, line_color="rgba(200,80,40,0.35)", line_width=1)
    fa.update_layout(height=380, xaxis_title="Vitesse (kn)", yaxis_title="t/h", yaxis2=dict(title="t pour 10 nm", overlaying="y", side="right"), margin=dict(l=0, r=0, t=10, b=0)); show(fa)
    st.caption("Traits fins orange : vitesse minimale requise par chaque étape. Quand elle dépasse v*, l'horaire (et non la physique du navire) fixe la vitesse.")
    st.subheader("Sensibilité du coût économique aux hypothèses (±20 %)")
    base = M.totals(M.run(legs, ship, P, "économique"))["cost_eur"]; rows = []
    for name, key, fac in [("Prix du carburant","price_fuel",None),("Prix du CO₂","price_co2",None),("Charge hôtelière h","h",None),("Coefficient k","k",None),("Facteur CO₂","co2_factor",None)]:
        out = []
        for m_ in (0.8, 1.2):
            q = dict(P); q[key] = P[key]*m_; out.append(M.totals(M.run(legs, ship, q, "économique"))["cost_eur"]-base)
        rows.append((name, out[0], out[1]))
    for m_name, m_ in [("Distances", None)]:
        out = []
        for f_ in (0.9, 1.1):
            l2 = legs.copy(); l2["distance_nm"] *= f_; out.append(M.totals(M.run(l2, ship, P, "économique"))["cost_eur"]-base)
        rows.append(("Distances", out[0], out[1]))
    tor = pd.DataFrame(rows, columns=["paramètre","−20 % (−10 % distances)","+20 % (+10 % distances)"]).assign(amplitude=lambda d: d.iloc[:,1].abs()+d.iloc[:,2].abs()).sort_values("amplitude")
    ft = go.Figure(); ft.add_trace(go.Bar(y=tor["paramètre"], x=tor.iloc[:,1], orientation="h", name="−20 %")); ft.add_trace(go.Bar(y=tor["paramètre"], x=tor.iloc[:,2], orientation="h", name="+20 %"))
    ft.update_layout(barmode="relative", height=340, xaxis_title="Variation du coût total (€)", margin=dict(l=0, r=0, t=10, b=0)); show(ft)
    st.subheader("Valeur d'une heure de marge supplémentaire")
    gain = []
    for _, l in legs.iterrows():
        a = legs[legs.leg_id == l.leg_id]; q1 = dict(P); q2 = dict(P); q2["late_tol"] = P["late_tol"]+1
        c1 = M.run(a, ship, q1, "économique").cost_eur.iloc[0]; c2 = M.run(a, ship, q2, "économique").cost_eur.iloc[0]; gain.append((l.label, c1-c2))
    table(pd.DataFrame(gain, columns=["étape","gain si l'arrivée tardive tolérée augmente d'1 h (€)"]).round(0))
    st.caption("Équivalent de la variable duale de la contrainte d'horaire : plus l'étape est rapide, plus une heure de marge vaut cher.")

# ---------------- 7 Graphe interactif ----------------
COLORS = {"Ship":"#5b3a9e","Route":"#e8742a","Leg":"#7fc6e8","Waypoint":"#d7a53c","Port":"#1fa3a3","WeatherZone":"#9a6b3a","Regulation":"#b79ad6","WeatherPoint":"#6bbf59","Scenario":"#e45c8f"}
with tabs[7]:
    st.subheader("Graphe de connaissances interactif")
    st.success(f"Connecté à Neo4j : {fr(data['counts']['nœuds'],0)} nœuds, {fr(data['counts']['relations'],0)} relations")
    lab = data["label_counts"].set_index("label").n.to_dict() if not data["label_counts"].empty else {}
    rel = data["rel_counts"].set_index("type").n.to_dict() if not data["rel_counts"].empty else {}
    chk = pd.DataFrame([("nœud", k, v, lab.get(k, 0)) for k, v in D.EXPECTED_NODES.items()] + [("relation", k, v, rel.get(k, 0)) for k, v in D.EXPECTED_RELS.items()], columns=["type", "élément", "attendu", "trouvé"])
    chk["statut"] = np.where(chk.attendu == chk["trouvé"], "✅", "❌")
    if (chk.statut == "✅").all():
        st.success("Import complet : le graphe contient exactement ce qui est attendu.")
    else:
        st.warning("Des écarts existent : réimporter les données avec le script Python et l'option --reset (voir NEO4J_GUIDE.md).")
    g = data["graph"]

    if g.empty:
        st.warning("Le graphe est vide : vérifiez les données chargées.")
    else:
        types = sorted(set(g.stype) | set(g.ttype))
        keep = st.multiselect("Types de nœuds affichés", types, default=types)
        focus = st.selectbox("Centrer sur un nœud (et ses voisins)", ["Tout le graphe"] + sorted(set(g.sname) | set(g.tname)))
        f = g[g.stype.isin(keep) & g.ttype.isin(keep)]
        if focus != "Tout le graphe":
            f = f[(f.sname == focus) | (f.tname == focus)]
        from pyvis.network import Network
        net = Network(height="650px", width="100%", directed=True, cdn_resources="in_line")
        for r in f.itertuples():
            for i, t, n in [(r.sid, r.stype, r.sname), (r.tid, r.ttype, r.tname)]:
                net.add_node(i, label=str(n), title=f"{t} : {n}", color=COLORS.get(t, "#999999"))
            net.add_edge(r.sid, r.tid, title=r.rel, label=r.rel if focus != "Tout le graphe" else "")
        st.caption(f"{len(net.nodes)} nœuds · {len(f)} relations (observations météo détaillées non affichées). Faites glisser les nœuds, zoomez à la molette, survolez pour les détails.")
        html = net.generate_html()
        if hasattr(st, "iframe"):
            st.iframe(html, height=670)
        else:
            import streamlit.components.v1 as components
            components.html(html, height=670)

    with st.expander("Vérification de l'import"):
        st.markdown("Comparaison avec le script d'import :")
        table(chk)
