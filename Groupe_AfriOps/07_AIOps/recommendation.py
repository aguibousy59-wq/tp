def recommend(cpu, latency, error_rate):
    actions = []
    if cpu > 85:
        actions.append("Investigate CPU saturation")
    if latency > 1000:
        actions.append("Check service dependencies")
    if error_rate > 0.10:
        actions.append("Open incident and inspect logs")
    if not actions:
        actions.append("Continue monitoring")
    return actions

print(recommend(97, 1850, 0.25))
