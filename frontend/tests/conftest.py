"""Site HTTP éphémère partagé entre les parcours navigateur."""
import socket
import threading
import time

import pytest
import uvicorn

from backend.app.biometrics.fingerprint import FingerprintCandidate
from backend.app.fusion.calibration import CalibrationProfile
from backend.app.fusion.service import ValidatedDecisionSettings
from backend.tests.test_api_end_to_end import _context


def _rank_fingerprints(_template, records, _jar, **kwargs):
    return tuple(FingerprintCandidate(record["patient_id"], 90.0, i)
                 for i, record in enumerate(records, start=1))


@pytest.fixture
def site():
    # Valeurs déterministes réservées à la base synthétique du test.
    app, seeds = _context(
        fingerprint_jar_file="simulation",
        fingerprint_extractor=lambda *args, **kwargs: b"synthetic-fingerprint",
        fingerprint_matcher=_rank_fingerprints,
        fingerprint_profile=CalibrationProfile(
            "fingerprint", "SourceAFIS", "3.18.1", "sourceafis_similarity",
            True, 0.0, 100.0, "finger-test",
        ),
        face_profile=CalibrationProfile(
            "face", "facenet-pytorch", "2.6.0", "cosine_similarity",
            True, -1.0, 1.0, "face-test",
        ),
        validated_settings=ValidatedDecisionSettings(
            validation_reference="simulation-test", fingerprint_profile_id="finger-test",
            fingerprint_threshold=0.7, fingerprint_margin=0.05, face_profile_id="face-test",
            fusion_threshold=0.7, fusion_margin=0.05, face_weight=0.5,
        ),
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = "http://127.0.0.1:" + str(sock.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False, ws="none"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while thread.is_alive() and not server.started and time.monotonic() < deadline:
                time.sleep(0.02)
            assert server.started, "Échec du démarrage d’Uvicorn"
            yield origin, seeds, app.state.context.repository
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive()
