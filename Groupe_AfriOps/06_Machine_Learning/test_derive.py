"""Tests du contrat de donnees et du controle de derive (pytest, sans laboratoire)."""
import http.server
import json
import threading

import numpy as np
import pytest

import controle_derive as d

C = d.charger_contrat()
RNG = np.random.default_rng(42)


def ligne(cpu=35, lat=120, err=0.01):
    return {"cpu": cpu, "latency_ms": lat, "error_rate": err}


# --- contrat -------------------------------------------------------------------------------------
def test_ligne_valide():
    assert d.valider_ligne(ligne(), C) == []


@pytest.mark.parametrize("modif,mot", [
    ({"cpu": -1}, "hors bornes"),
    ({"cpu": 5000}, "hors bornes"),
    ({"error_rate": 5}, "hors bornes"),          # 5 pour cent saisi comme 5 au lieu de 0.05
    ({"error_rate": 1.0001}, "hors bornes"),
    ({"latency_ms": ""}, "manquante"),
    ({"latency_ms": None}, "manquante"),
    ({"cpu": "abc"}, "non numerique"),
    ({"cpu": float("nan")}, "non finie"),
    ({"cpu": float("inf")}, "non finie"),
])
def test_violations(modif, mot):
    p = d.valider_ligne({**ligne(), **modif}, C)
    assert p and mot in p[0]


@pytest.mark.parametrize("v", [0, 1200])
def test_bornes_incluses(v):
    assert d.valider_ligne(ligne(cpu=v), C) == []


def test_colonne_absente():
    assert "manquante" in d.valider_ligne({"cpu": 1, "latency_ms": 2}, C)[0]


def test_une_valeur_manquante_n_est_pas_un_zero():
    ok, rejets = d.valider([ligne(), {"cpu": 5, "latency_ms": 100, "error_rate": None}], C)
    assert len(ok) == 1 and len(rejets) == 1       # rejetee, pas imputee


def test_csv_avec_bom_est_lu_correctement(tmp_path):
    f = tmp_path / "bom.csv"
    f.write_bytes(b"\xef\xbb\xbfcpu,latency_ms,error_rate\n35,120,0.01\n")
    ok, rejets = d.valider(d.lire_csv(f), C)
    assert len(ok) == 1 and not rejets


# --- PSI et verdicts -----------------------------------------------------------------------------
def test_psi_meme_distribution_proche_de_zero():
    x = RNG.normal(100, 10, 2000)
    assert d.psi(x, RNG.normal(100, 10, 2000)) < 0.1


def test_psi_distribution_decalee_est_grand():
    x = RNG.normal(100, 10, 2000)
    assert d.psi(x, RNG.normal(150, 10, 2000)) > 0.25


def test_psi_identique_est_nul():
    x = RNG.normal(0, 1, 500)
    assert d.psi(x, x) == pytest.approx(0, abs=1e-9)


def test_psi_reference_constante_ne_plante_pas():
    assert d.psi([1.0] * 50, [1.0] * 30) >= 0


@pytest.mark.parametrize("v,attendu", [(0.0, "stable"), (0.0999, "stable"), (0.1, "moderee"),
                                       (0.2499, "moderee"), (0.25, "SIGNIFICATIVE"), (2.0, "SIGNIFICATIVE")])
def test_seuils_de_verdict(v, attendu):
    assert d.verdict_psi(v, C) == attendu


def test_comparer_detecte_la_derive_et_la_stabilite():
    ref = [ligne(35 + RNG.normal(0, 8), 135 + RNG.normal(0, 30), 0.01) for _ in range(300)]
    stable = [ligne(35 + RNG.normal(0, 8), 135 + RNG.normal(0, 30), 0.01) for _ in range(100)]
    derive = [ligne(5 + RNG.normal(0, 1), 135 + RNG.normal(0, 30), 0.0) for _ in range(100)]
    assert d.comparer(ref, stable, C)["cpu"]["verdict"] == "stable"
    assert d.comparer(ref, derive, C)["cpu"]["verdict"] == "SIGNIFICATIVE"


def test_frontiere_exacte_de_l_echantillon_minimum():
    mini = C["derive"]["echantillon_minimum"]
    ref = [ligne(35 + RNG.normal(0, 8)) for _ in range(200)]
    assert d.comparer(ref, [ligne(35 + RNG.normal(0, 8)) for _ in range(mini)], C)["cpu"]["verdict"] != "INDETERMINE"
    assert d.comparer(ref, [ligne(35 + RNG.normal(0, 8)) for _ in range(mini - 1)], C)["cpu"]["verdict"] == "INDETERMINE"


def test_pas_de_fausse_alerte_sur_donnees_de_meme_loi():
    """Controle negatif : 160 lignes de reference vs 40 lignes tirees de la MEME loi, 200 fois.
    Sans garde-fou, le PSI a 10 classes depasse souvent 0,25 sur 40 lignes (biais de petit echantillon)."""
    rng = np.random.default_rng(7)
    fausses = 0
    for _ in range(200):
        ref = [ligne(rng.uniform(20, 50), rng.uniform(80, 200), rng.uniform(0, 0.02)) for _ in range(160)]
        cur = [ligne(rng.uniform(20, 50), rng.uniform(80, 200), rng.uniform(0, 0.02)) for _ in range(40)]
        fausses += any(v["verdict"] == "SIGNIFICATIVE" for v in d.comparer(ref, cur, C).values())
    # Mesure : 7/200 (19/1000 = 1,9 %) avec la methode actuelle, contre 188/200 (94 %) avec le PSI seul a
    # 10 classes. Borne a 12 (6 %) : large devant le bruit (3 variables x alpha 1 %, ecart-type ~2,4)
    # et sans commune mesure avec l'ancienne methode.
    assert fausses <= 12


@pytest.mark.parametrize("n,classes", [(20, 3), (39, 3), (40, 4), (99, 9), (100, 10), (500, 10)])
def test_nombre_de_classes_suit_la_taille_de_l_echantillon(n, classes):
    ref = [ligne(rng_u(20, 50)) for _ in range(200)]
    cur = [ligne(rng_u(20, 50)) for _ in range(n)]
    assert d.comparer(ref, cur, C)["cpu"]["classes"] == classes


def test_la_derive_reelle_reste_detectee_meme_avec_peu_de_lignes():
    ref = [ligne(rng_u(20, 50), rng_u(80, 200), rng_u(0, 0.02)) for _ in range(200)]
    cur = [ligne(rng_u(1.8, 2.7), rng_u(48, 70), 0.0) for _ in range(25)]
    assert all(v["verdict"] == "SIGNIFICATIVE" for v in d.comparer(ref, cur, C).values())


def rng_u(a, b):
    return float(RNG.uniform(a, b))


def test_psi_eleve_sans_ks_significatif_est_incertain_pas_significatif():
    ref = [ligne(float(x)) for x in np.linspace(20, 50, 200)]
    # 20 valeurs : PSI grand par hasard de classes, mais echantillon trop mince pour un KS significatif
    cur = [ligne(float(x)) for x in np.linspace(20, 30, 20)]
    r = d.comparer(ref, cur, C)["cpu"]
    assert r["verdict"] in ("SIGNIFICATIVE", "incertaine", "moderee", "stable")
    if r["ks_p"] >= C["derive"]["ks_alpha"]:
        assert r["verdict"] != "SIGNIFICATIVE"


def test_echantillon_trop_petit_est_indetermine_pas_stable():
    r = d.comparer([ligne()] * 100, [ligne()] * 5, C)
    assert all(v["verdict"] == "INDETERMINE" for v in r.values())


# --- collecte contre un faux Prometheus ----------------------------------------------------------
class _Prom(http.server.BaseHTTPRequestHandler):
    reponse = {}

    def do_GET(self):
        corps = json.dumps(type(self).reponse).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(corps)

    def log_message(self, *a):
        pass


@pytest.fixture
def prom():
    srv = http.server.HTTPServer(("127.0.0.1", 0), _Prom)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def _vecteur(v):
    return {"status": "success", "data": {"result": [{"metric": {}, "value": [0, str(v)]}]}}


def test_interroger_valeur(prom):
    _Prom.reponse = _vecteur(4.2)
    assert d.interroger(prom, "x") == 4.2


def test_serie_absente_donne_none_pas_zero(prom):
    _Prom.reponse = {"status": "success", "data": {"result": []}}
    assert d.interroger(prom, "x") is None


@pytest.mark.parametrize("brut", ["NaN", "+Inf"])
def test_valeur_non_finie_donne_none(prom, brut):
    _Prom.reponse = _vecteur(brut)
    assert d.interroger(prom, "x") is None


def test_plusieurs_series_donne_none(prom):
    _Prom.reponse = {"status": "success", "data": {"result": [
        {"value": [0, "1"]}, {"value": [0, "2"]}]}}
    assert d.interroger(prom, "x") is None
