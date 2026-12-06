"""Experience AIOps : n'ecrit AUCUN fichier (les artefacts de reference restent intacts).
Usage : python aiops_experiment.py [contamination] [pente]"""
import sys, random
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LinearRegression

cont = float(sys.argv[1]) if len(sys.argv) > 1 else .05
pente = float(sys.argv[2]) if len(sys.argv) > 2 else 4
random.seed(42)
rows = [[random.uniform(20,50), random.uniform(80,200), random.uniform(0,.02)] for _ in range(200)]
model = IsolationForest(contamination=cont, random_state=42).fit(rows[:160])
fp = int(sum(model.predict(rows[160:]) == -1))
cases = [[30,100,.005],[60,250,.02],[85,900,.10],[99,2500,.30]]
pred = model.predict(cases)
print(f"contamination={cont} | faux positifs holdout: {fp}/40")
for c, p in zip(cases, pred):
    print(f"  CPU={c[0]:>3} lat={c[1]:>4} err={c[2]:<5} -> {'ANOMALIE' if p == -1 else 'normal'}")
trend = LinearRegression().fit([[i] for i in range(10)], [40+pente*i for i in range(10)])
print(f"  prevision CPU a 2 intervalles (pente {pente}): {trend.predict([[11]])[0]:.1f} %")
