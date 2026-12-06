import csv,random,joblib
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LinearRegression
random.seed(42)
rows=[[random.uniform(20,50),random.uniform(80,200),random.uniform(0,.02)] for _ in range(200)]
with open('telemetry.csv','w',newline='') as f:
    out=csv.writer(f);out.writerow(['cpu','latency_ms','error_rate']);out.writerows(rows)
model=IsolationForest(contamination=.05,random_state=42).fit(rows[:160]);joblib.dump(model,'model_v1.joblib')
print('Normal holdout flagged:',sum(model.predict(rows[160:])==-1),'/40')
for sample in ([35,120,.01],[97,1850,.25]):
    flag=model.predict([sample])[0]==-1
    print(sample,'anomaly' if flag else 'normal','inspect logs and dependencies; human approval' if flag else 'observe')
trend=LinearRegression().fit([[i] for i in range(10)],[40+4*i for i in range(10)])
print('CPU forecast in 2 intervals:',trend.predict([[11]])[0],'% (synthetic linear trend)')
