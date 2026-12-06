import math, decision
D = decision.decide
CASES = [  # (cpu, latence_ms, erreur_fraction, attendu)
 (35,120,.01,'NORMAL'),(75,600,.06,'WARNING'),(97,1850,.25,'CRITICAL'),(30,1500,.01,'CRITICAL'),(90,100,0,'CRITICAL'),
 # frontieres CPU
 (70,100,0,'NORMAL'),(70.1,100,0,'WARNING'),(85,100,0,'WARNING'),(85.1,100,0,'CRITICAL'),
 # frontieres latence
 (30,500,0,'NORMAL'),(30,501,0,'WARNING'),(30,1000,0,'WARNING'),(30,1001,0,'CRITICAL'),
 # frontieres erreur
 (30,100,.05,'NORMAL'),(30,100,.051,'WARNING'),(30,100,.10,'WARNING'),(30,100,.101,'CRITICAL'),
 # entrees invalides
 (None,100,0,'UNKNOWN'),(30,None,0,'UNKNOWN'),(30,100,None,'UNKNOWN'),(-1,100,0,'UNKNOWN'),
 (30,-5,0,'UNKNOWN'),(30,100,-.1,'UNKNOWN'),(30,100,1.5,'UNKNOWN'),(float('nan'),100,0,'UNKNOWN'),(30,float('inf'),0,'UNKNOWN'),
]
ko = 0
for cpu, lat, err, exp in CASES:
    got = D(cpu, lat, err)[0]
    ok = got == exp; ko += not ok
    print(('OK  ' if ok else 'FAIL'), (cpu, lat, err), 'attendu', exp, 'obtenu', got)
print(f'{len(CASES)-ko}/{len(CASES)} tests reussis'); raise SystemExit(1 if ko else 0)
