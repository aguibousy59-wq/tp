import json
import random

import pytest

import main_aiops
import train_baseline as tb


def sample(**kw):
    base = dict(up=1.0, cpu=4.0, latency_ms=220.0, error=0.0, traffic=1.0, error_msg=None)
    base.update(kw)
    return base


@pytest.mark.parametrize("bad", [
    dict(up=0.0), dict(up=None), dict(traffic=0.0), dict(traffic=None),
    dict(cpu=None), dict(latency_ms=None), dict(error=None),
    dict(error_msg="URLError"),
    dict(latency_ms=600.0),      # WARNING : pas une reference saine
    dict(error=1.0),             # CRITICAL
])
def test_releve_douteux_jamais_en_reference(bad):
    assert tb.healthy(sample(**bad)) is False


def test_releve_sain_accepte():
    assert tb.healthy(sample()) is True


def test_gather_filtre_et_compte():
    seq = iter([sample(), sample(up=0.0), sample(), sample(error=1.0), sample()])
    pauses = []
    rows, rejected = tb.gather(5, 3, collector=lambda base=None: next(seq), sleep=pauses.append)
    assert len(rows) == 3 and rejected == 2 and pauses == [3, 3, 3, 3]


def cluster(n=40, seed=1):
    r = random.Random(seed)
    return [[r.uniform(2, 6), r.uniform(180, 260), 0.0] for _ in range(n)]


# ---------- statistiques robustes ----------
def test_un_pic_isole_n_gonfle_pas_la_reference():
    s = tb.robust_stats([100.0] * 9 + [5000.0], min_sigma=10.0)
    assert s["median"] == 100.0 and s["sigma"] == 10.0          # une moyenne / un ecart-type serait fausse


def test_plancher_sur_ecart_nul():
    assert tb.robust_stats([3.0] * 20, min_sigma=0.5)["sigma"] == 0.5   # 0,1 x 3 = 0,3 < plancher 0,5


def test_k_au_moins_5_et_marge_sur_le_pire_releve():
    base = tb.fit(cluster())
    assert base["k"] >= tb.K_MIN
    assert base["k"] >= round(tb.K_MARGIN * base["worst_train_z"], 2) - 0.01


def test_k_suit_le_pire_releve_quand_la_base_est_etalee():
    rows = [[4.0, 100.0, 0.0]] * 20 + [[4.0, 450.0, 0.0]]       # un releve sain mais eloigne du lot
    base = tb.fit(rows)
    assert base["worst_train_z"] == pytest.approx(35.0) and base["k"] == pytest.approx(43.75)
    assert not any(tb.is_anomalous(base, r)[0] for r in rows)     # la base elle-meme reste "saine"


def test_aucun_releve_d_entrainement_n_est_une_anomalie():
    rows = cluster(60, seed=7)
    base = tb.fit(rows)
    assert not any(tb.is_anomalous(base, r)[0] for r in rows)


def test_panne_de_latence_a_cpu_typique_est_vue_et_nommee():
    base = tb.fit(cluster())
    cpu_typique = base["stats"]["cpu"]["median"]
    anomalous, z, worst = tb.is_anomalous(base, [cpu_typique, 4000.0, 1.0])
    assert anomalous is True and worst == "latency_ms" and abs(z["latency_ms"]) > 50


def test_frontiere_exacte_du_seuil_k():
    base = {"stats": {"cpu": {"median": 4.0, "sigma": 0.5}, "latency_ms": {"median": 100.0, "sigma": 10.0}}, "k": 5.0}
    assert tb.is_anomalous(base, [4.0, 150.0, 0.0])[0] is False     # ecart = 5,0 exactement : pas depasse
    assert tb.is_anomalous(base, [4.0, 150.1, 0.0])[0] is True
    assert tb.is_anomalous(base, [4.0, 50.0, 0.0])[0] is False      # ecart negatif symetrique
    assert tb.is_anomalous(base, [4.0, 49.9, 0.0])[0] is True


def test_etat_sain_central_n_est_pas_une_anomalie():
    base = tb.fit(cluster())
    assert tb.is_anomalous(base, [4.0, 220.0, 0.0])[0] is False


def test_erreur_non_comparee_a_la_reference():
    base = tb.fit(cluster())
    assert set(tb.zscores(base["stats"], [4.0, 220.0, 1.0])) == {"cpu", "latency_ms"}


def test_train_decoupe_80_20_et_voit_toutes_les_pannes():
    base, rep = tb.train(cluster())
    assert rep["fit"] == 32 and rep["holdout"] == 8
    assert 0 <= rep["holdout_false_positives"] <= rep["holdout"]
    assert rep["stress_detected"] == rep["stress_points"] == 3
    assert set(base["stats"]) == {"cpu", "latency_ms"}


def test_refuse_de_construire_sans_assez_de_releves(tmp_path, capsys):
    out = tmp_path / "b.json"
    code = tb.main(["--samples", "5", "--min-samples", "20", "--out", str(out)],
                   collector=lambda base=None: sample(up=0.0), sleep=lambda s: None)
    assert code == 2 and not out.exists()
    assert "Refuse" in capsys.readouterr().out


@pytest.fixture
def baseline_file(tmp_path):
    seq = iter(cluster(30))
    col = lambda base=None: sample(cpu=(r := next(seq))[0], latency_ms=r[1])
    out = tmp_path / "baseline_lab.json"
    assert tb.main(["--samples", "30", "--min-samples", "20", "--out", str(out)],
                   collector=col, sleep=lambda s: None) == 0
    return out


def test_fichier_de_reference_complet(baseline_file):
    info = json.loads(baseline_file.read_text(encoding="utf-8"))
    assert info["kind"] == "robust-median-mad" and info["samples"] == 30
    assert set(info["stats"]) == {"cpu", "latency_ms"} and info["k"] >= tb.K_MIN


# ---------- signal affiche par le pipeline ----------
def test_signal_nomme_la_metrique_en_cause(baseline_file):
    sig = main_aiops.baseline_signal(sample(latency_ms=4775.0, error=0.56), str(baseline_file))
    assert sig["anomaly"] is True and sig["worst_metric"] == "latency_ms" and sig["advisory_only"] is True
    assert "latency_ms" in sig["out_of_baseline_range"]


def test_signal_sain_et_dans_la_plage(baseline_file):
    sig = main_aiops.baseline_signal(sample(cpu=4.0, latency_ms=220.0), str(baseline_file))
    assert sig["anomaly"] is False and sig["out_of_baseline_range"] == []


def test_charge_jamais_vue_signalee_comme_hors_plage(baseline_file):
    sig = main_aiops.baseline_signal(sample(cpu=40.0, latency_ms=220.0), str(baseline_file))
    assert sig["anomaly"] is True and sig["worst_metric"] == "cpu" and "cpu" in sig["out_of_baseline_range"]


def test_signal_absent_sans_fichier_ou_sans_donnee(tmp_path, baseline_file):
    assert main_aiops.baseline_signal(sample(), str(tmp_path / "absent.json")) is None
    assert main_aiops.baseline_signal(sample(cpu=None), str(baseline_file)) is None
    assert main_aiops.baseline_signal(sample(), "") is None


def test_reference_corrompue_ne_plante_pas(tmp_path):
    bad = tmp_path / "baseline_lab.json"
    bad.write_text("pas du json", encoding="utf-8")
    sig = main_aiops.baseline_signal(sample(), str(bad))
    assert sig["anomaly"] is None and "error" in sig


def test_le_signal_ne_change_pas_l_etat(baseline_file, tmp_path, monkeypatch):
    """La reference est indicative : un releve sain reste NORMAL meme si la reference le juge anormal."""
    log = str(tmp_path / "j.jsonl")
    args = main_aiops.parser().parse_args(["--log", log, "--baseline", str(baseline_file), "--samples", "1"])
    ev = main_aiops.run(args, collector=lambda *a, **k: sample(cpu=40.0, latency_ms=220.0))
    assert ev["state"] == "NORMAL" and ev["baseline_signal"]["anomaly"] is True
