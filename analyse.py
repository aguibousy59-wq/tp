import joblib
import pandas as pd

model = joblib.load("model_v1.joblib")
data = [[35, 120, 0.01], [45, 150, 0.02],
        [60, 250, 0.05], [85, 950, 0.15],
        [97, 1850, 0.25], [99, 2500, 0.30]]
df = pd.DataFrame(data, columns=["CPU", "Latency", "Error_Rate"])
df["Prediction"] = model.predict(data)
df["Status"] = df["Prediction"].map({1: "NORMAL", -1: "ANOMALY"})
df["Score"] = model.decision_function(data)
print(df.to_string(index=False))
