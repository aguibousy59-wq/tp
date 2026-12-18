"""Tests de la sonde de paiement (pytest, sans laboratoire : serveur HTTP local factice)."""
import http.server
import json
import threading

import pytest

import sonde_paiement as s


# --- classification : valeurs limites -------------------------------------------------------------
@pytest.mark.parametrize("statut,lat,err,attendu", [
    (200, 0.05, None, "OK"),
    (200, 1.0, None, "OK"),            # exactement le seuil : pas lent
    (200, 1.001, None, "SLOW"),
    (503, 0.02, None, "FAIL"),
    (500, 0.02, None, "FAIL"),
    (404, 0.02, None, "FAIL"),
    (None, 6.0, "TimeoutError", "DOWN"),
    (200, 0.05, "ConnectionRefusedError", "DOWN"),   # une erreur prime toujours
])
def test_classer(statut, lat, err, attendu):
    assert s.classer(statut, lat, err, seuil_s=1.0) == attendu


# --- suivi : alerte apres N echecs consecutifs, reprise au premier OK ----------------------------
def test_alerte_apres_deux_echecs_et_reprise():
    t = s.Suivi(2)
    assert [t.ajouter(e) for e in ["OK", "FAIL", "FAIL", "FAIL", "OK", "OK"]] == \
        [None, None, "ALERTE", None, "REPRISE", None]


def test_un_echec_isole_ne_declenche_rien():
    t = s.Suivi(2)
    assert [t.ajouter(e) for e in ["OK", "FAIL", "OK", "FAIL", "OK"]] == [None] * 5


def test_slow_compte_comme_echec():
    t = s.Suivi(2)
    assert [t.ajouter(e) for e in ["SLOW", "SLOW"]] == [None, "ALERTE"]


def test_une_seule_alerte_pendant_une_panne():
    t = s.Suivi(1)
    evts = [t.ajouter("DOWN") for _ in range(5)]
    assert evts.count("ALERTE") == 1


# --- mesure reelle contre un faux serveur ---------------------------------------------------------
class _Faux(http.server.BaseHTTPRequestHandler):
    code = 200

    def do_POST(self):
        self.send_response(type(self).code)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


@pytest.fixture
def serveur():
    srv = http.server.HTTPServer(("127.0.0.1", 0), _Faux)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    _Faux.code = 200


def test_mesure_ok_et_fail(serveur):
    url = f"http://127.0.0.1:{serveur.server_port}/payment/1"
    assert s.mesurer(url, 2)[0] == 200
    _Faux.code = 503
    assert s.mesurer(url, 2)[0] == 503


def test_mesure_sans_serveur_est_down():
    statut, _, err = s.mesurer("http://127.0.0.1:1/payment/1", 1)
    assert statut is None and err is not None
    assert s.classer(statut, 0, err) == "DOWN"


def test_main_ecrit_un_journal_json(serveur, tmp_path):
    j = tmp_path / "j.jsonl"
    s.main(["--url", f"http://127.0.0.1:{serveur.server_port}/payment/1", "--intervalle", "0.05",
            "--duree", "0.3", "--journal", str(j)])
    lignes = [json.loads(x) for x in j.read_text().splitlines()]
    assert lignes and all(x["etat"] == "OK" and x["http"] == 200 for x in lignes)
