import io
import json
import math

import pytest

import decision
import main_aiops
import prometheus_collect as pc

NAN, INF = float("nan"), float("inf")

# (cpu, latence_ms, erreur_fraction, attendu) : attendus ecrits AVANT execution
CASES = [
    # tableau du guide
    (35, 120, .01, "NORMAL"), (75, 600, .06, "WARNING"), (97, 1850, .25, "CRITICAL"),
    (30, 1500, .01, "CRITICAL"), (90, 100, 0, "CRITICAL"),
    # frontieres : le seuil lui-meme n'est pas depasse, la valeur juste au-dessus l'est
    (70, 100, 0, "NORMAL"), (70.1, 100, 0, "WARNING"), (85, 100, 0, "WARNING"), (85.1, 100, 0, "CRITICAL"),
    (30, 500, 0, "NORMAL"), (30, 501, 0, "WARNING"), (30, 1000, 0, "WARNING"), (30, 1001, 0, "CRITICAL"),
    (30, 100, .05, "NORMAL"), (30, 100, .051, "WARNING"), (30, 100, .10, "WARNING"), (30, 100, .101, "CRITICAL"),
    # entrees invalides : jamais NORMAL par defaut
    (None, 100, 0, "UNKNOWN"), (30, None, 0, "UNKNOWN"), (30, 100, None, "UNKNOWN"),
    (-1, 100, 0, "UNKNOWN"), (30, -5, 0, "UNKNOWN"), (30, 100, -.1, "UNKNOWN"), (30, 100, 1.5, "UNKNOWN"),
    (NAN, 100, 0, "UNKNOWN"), (30, INF, 0, "UNKNOWN"), (True, 100, 0, "UNKNOWN"), ("40", 100, 0, "UNKNOWN"),
]


@pytest.mark.parametrize("cpu,lat,err,expected", CASES)
def test_decide(cpu, lat, err, expected):
    assert decision.decide(cpu, lat, err)[0] == expected


def test_decide_actions_multiples():
    state, actions = decision.decide(97, 1850, .25)
    assert state == "CRITICAL" and actions == ["Inspect CPU", "Inspect dependencies", "Open incident"]


def test_seuils_modifiables():
    th = dict(decision.THRESHOLDS, cpu_crit=50)
    assert decision.decide(60, 100, 0, th)[0] == "CRITICAL"
    assert decision.decide(60, 100, 0)[0] == "NORMAL"


# ---------- evaluate : cas systeme ----------
def metrics(**kw):
    base = dict(up=1.0, cpu=3.0, latency_ms=210.0, error=0.0, traffic=0.9, error_msg=None)
    base.update(kw)
    return base


def test_evaluate_sain():
    assert main_aiops.evaluate(metrics())[0] == "NORMAL"


def test_evaluate_prometheus_injoignable():
    state, _, notes = main_aiops.evaluate(metrics(error_msg="URLError"))
    assert state == "UNKNOWN" and "injoignable" in notes[0]


def test_evaluate_cible_absente_et_down():
    assert main_aiops.evaluate(metrics(up=None))[0] == "UNKNOWN"
    assert main_aiops.evaluate(metrics(up=0.0))[0] == "CRITICAL"


def test_evaluate_sans_trafic_donne_unknown_pas_normal():
    state, _, notes = main_aiops.evaluate(metrics(traffic=None, latency_ms=None, error=None))
    assert state == "UNKNOWN" and any("trafic" in n for n in notes)


def test_evaluate_panne_detectee():
    assert main_aiops.evaluate(metrics(error=1.0))[0] == "CRITICAL"


# ---------- collecteur avec reponses simulees ----------
def fake_response(payload):
    return lambda url, timeout=5: io.BytesIO(json.dumps(payload).encode())


def prom(value=None, status="success", n=1):
    rows = [{"value": [0, value]} for _ in range(n)] if value is not None else []
    return {"status": status, "data": {"result": rows}}


def test_query_valeur(monkeypatch):
    monkeypatch.setattr(pc, "urlopen", fake_response(prom("42.5")))
    assert pc.query("x") == 42.5


def test_query_absente_nan_et_multiple(monkeypatch):
    monkeypatch.setattr(pc, "urlopen", fake_response(prom()))
    assert pc.query("x") is None
    monkeypatch.setattr(pc, "urlopen", fake_response(prom("NaN")))
    assert pc.query("x") is None
    monkeypatch.setattr(pc, "urlopen", fake_response(prom("1", n=2)))
    assert pc.query("x") is None


@pytest.mark.parametrize("given,expected", [
    ("http://localhost:9090", "http://127.0.0.1:9090"),
    ("http://localhost", "http://127.0.0.1"),
    ("http://prometheus:9090", "http://prometheus:9090"),        # reseau Docker : inchange
    ("http://127.0.0.1:9090", "http://127.0.0.1:9090"),
    ("http://monlocalhost.example:9090", "http://monlocalhost.example:9090"),
])
def test_localhost_remplace_par_127(given, expected):
    assert pc.fast_base(given) == expected


def test_query_utilise_l_adresse_rapide(monkeypatch):
    seen = []
    def spy(url, timeout=5):
        seen.append(url)
        return io.BytesIO(json.dumps(prom("1")).encode())
    monkeypatch.setattr(pc, "urlopen", spy)
    pc.query("x", base="http://localhost:9090")
    assert seen[0].startswith("http://127.0.0.1:9090/api/v1/query?")


def test_query_statut_erreur(monkeypatch):
    monkeypatch.setattr(pc, "urlopen", fake_response(prom("1", status="error")))
    with pytest.raises(RuntimeError):
        pc.query("x")


def test_collect_reseau_tombe(monkeypatch):
    def boom(url, timeout=5):
        raise OSError("down")
    monkeypatch.setattr(pc, "urlopen", boom)
    out = pc.collect()
    assert out["error_msg"] == "OSError" and out["cpu"] is None and out["up"] is None


def test_aggregate_mediane_et_up_minimum():
    s = [dict(up=1, cpu=2, latency_ms=100, error=0, traffic=1),
         dict(up=1, cpu=50, latency_ms=9000, error=0, traffic=1),   # pic isole
         dict(up=0, cpu=4, latency_ms=120, error=None, traffic=1)]
    m = pc.aggregate(s)
    assert m["cpu"] == 4 and m["latency_ms"] == 120 and m["up"] == 0 and m["error"] == 0


def test_aggregate_tout_manquant():
    m = pc.aggregate([dict(up=None, cpu=None, latency_ms=None, error=None, traffic=None)] * 2)
    assert all(m[k] is None for k in ("up", "cpu", "latency_ms", "error", "traffic"))


def test_collect_samples_attend_entre_releves(monkeypatch):
    monkeypatch.setattr(pc, "collect", lambda base=None: metrics())
    pauses = []
    pc.collect_samples(3, 7, sleep=pauses.append)
    assert pauses == [7, 7]


# ---------- cycle d'approbation humaine ----------
def test_cycle_complet(tmp_path):
    log = str(tmp_path / "j.jsonl")
    ev = decision.audit(97, 1850, .25, path=log)
    assert ev["approval"] == "pending" and decision.status(ev["id"], log) == "pending"
    decision.record_approval(ev["id"], "Lead", True, "docker compose start customer", log)
    assert decision.status(ev["id"], log) == "approved"
    decision.record_verification(ev["id"], "NORMAL", {"cpu": 3}, log)
    assert decision.status(ev["id"], log) == "recovered"


def test_normal_ne_demande_pas_d_approbation(tmp_path):
    log = str(tmp_path / "j.jsonl")
    ev = decision.audit(35, 120, .01, path=log)
    assert ev["approval"] == "not_required"
    with pytest.raises(ValueError):
        decision.record_approval(ev["id"], "Lead", True, path=log)


def test_approbateur_obligatoire_et_id_inconnu(tmp_path):
    log = str(tmp_path / "j.jsonl")
    ev = decision.audit(97, 1850, .25, path=log)
    for bad in (None, "", "   "):
        with pytest.raises(ValueError):
            decision.record_approval(ev["id"], bad, True, path=log)
    with pytest.raises(ValueError):
        decision.record_approval("inconnu", "Lead", True, path=log)


def test_verification_sans_approbation_refusee(tmp_path):
    log = str(tmp_path / "j.jsonl")
    ev = decision.audit(97, 1850, .25, path=log)
    with pytest.raises(ValueError):
        decision.record_verification(ev["id"], "NORMAL", {}, log)
    decision.record_approval(ev["id"], "Lead", False, path=log)      # refus : toujours pas de verification
    assert decision.status(ev["id"], log) == "rejected"
    with pytest.raises(ValueError):
        decision.record_verification(ev["id"], "NORMAL", {}, log)


def test_reprise_non_prouvee(tmp_path):
    log = str(tmp_path / "j.jsonl")
    ev = decision.audit(97, 1850, .25, path=log)
    decision.record_approval(ev["id"], "Lead", True, "x", log)
    decision.record_verification(ev["id"], "CRITICAL", {}, log)
    assert decision.status(ev["id"], log) == "not_recovered"


def test_cli_de_bout_en_bout(tmp_path, monkeypatch, capsys):
    log = str(tmp_path / "j.jsonl")
    seq = iter([metrics(error=1.0), metrics()])       # panne, puis reprise
    monkeypatch.setattr(pc, "collect_samples", lambda *a, **k: next(seq))
    monkeypatch.setattr(main_aiops, "pc", pc)
    args = main_aiops.parser().parse_args(["--log", log, "--baseline", "", "--samples", "1"])
    ev = main_aiops.run(args, collector=pc.collect_samples)
    assert ev["state"] == "CRITICAL"
    args = main_aiops.parser().parse_args(["--log", log, "--approve", ev["id"], "--approver", "Lead",
                                           "--executed", "demarrage de wallet", "--verify", "--samples", "1"])
    main_aiops.approve(args, collector=pc.collect_samples)
    assert decision.status(ev["id"], log) == "recovered"
    assert "REPRISE PROUVEE" in capsys.readouterr().out

