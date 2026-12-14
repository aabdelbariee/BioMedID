-- Schéma métier E4. Le schéma E2 est initialisé séparément par
-- backend.app.security.db.init_security_db avant ce script.
-- Aucun champ ne contient d'image ou de gabarit biométrique en clair.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hospitals (
    hospital_id  TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'suspended', 'archived')),
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    CHECK (length(trim(hospital_id)) > 0),
    CHECK (length(trim(display_name)) > 0)
);

CREATE TABLE IF NOT EXISTS patients (
    patient_id  TEXT PRIMARY KEY,
    hospital_id TEXT NOT NULL REFERENCES hospitals(hospital_id),
    status      TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'suspended', 'deleted')),
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    CHECK (length(trim(patient_id)) > 0)
);

CREATE TABLE IF NOT EXISTS galleries (
    gallery_id   TEXT PRIMARY KEY,
    hospital_id  TEXT NOT NULL REFERENCES hospitals(hospital_id),
    display_name TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'suspended', 'archived')),
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    CHECK (length(trim(gallery_id)) > 0),
    CHECK (length(trim(display_name)) > 0)
);

CREATE TABLE IF NOT EXISTS biometric_references (
    reference_id       TEXT PRIMARY KEY,
    patient_id         TEXT NOT NULL REFERENCES patients(patient_id),
    gallery_id         TEXT NOT NULL REFERENCES galleries(gallery_id),
    modality           TEXT NOT NULL CHECK (modality IN ('face', 'fingerprint')),
    encrypted_template TEXT,
    crypto_nonce       TEXT,
    key_version        TEXT,
    template_format    TEXT NOT NULL,
    engine_name        TEXT NOT NULL,
    engine_version     TEXT NOT NULL,
    status             TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'suspended', 'revoked', 'deleted')),
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    CHECK (length(trim(reference_id)) > 0),
    CHECK (length(trim(template_format)) > 0),
    CHECK (length(trim(engine_name)) > 0),
    CHECK (length(trim(engine_version)) > 0),
    CHECK (
        (status = 'deleted' AND encrypted_template IS NULL AND crypto_nonce IS NULL AND key_version IS NULL)
        OR
        (status <> 'deleted' AND encrypted_template IS NOT NULL AND crypto_nonce IS NOT NULL AND key_version IS NOT NULL)
    )
);

CREATE TABLE IF NOT EXISTS emergency_cases (
    case_id            TEXT PRIMARY KEY,
    hospital_id        TEXT NOT NULL REFERENCES hospitals(hospital_id),
    gallery_id         TEXT REFERENCES galleries(gallery_id),
    temporary_identity TEXT,
    status             TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'closed', 'cancelled')),
    created_at         TEXT NOT NULL,
    closed_at          TEXT,
    updated_at         TEXT NOT NULL,
    CHECK (length(trim(case_id)) > 0),
    CHECK (
        (status = 'open' AND closed_at IS NULL) OR
        (status IN ('closed', 'cancelled') AND closed_at IS NOT NULL)
    )
);

CREATE TABLE IF NOT EXISTS search_results (
    result_id          TEXT PRIMARY KEY,
    case_id            TEXT NOT NULL REFERENCES emergency_cases(case_id),
    authorization_id   TEXT NOT NULL REFERENCES search_authorizations(authorization_id),
    gallery_id         TEXT NOT NULL REFERENCES galleries(gallery_id),
    candidate_id       TEXT REFERENCES patients(patient_id),
    decision           TEXT NOT NULL CHECK (decision IN ('candidate', 'inconclusive')),
    mode               TEXT NOT NULL CHECK (mode IN ('none', 'face_only', 'fingerprint_only', 'multimodal')),
    reason_code        TEXT,
    identity_status    TEXT NOT NULL CHECK (identity_status = 'unconfirmed'),
    score              REAL,
    face_score         REAL,
    fingerprint_score  REAL,
    fusion_score       REAL,
    score_type         TEXT,
    created_at         TEXT NOT NULL,
    CHECK (length(trim(result_id)) > 0),
    CHECK (decision = 'candidate' OR candidate_id IS NULL),
    CHECK (decision = 'candidate' OR reason_code IS NOT NULL),
    CHECK (decision = 'inconclusive' OR score IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS medical_summaries (
    summary_id       TEXT PRIMARY KEY,
    patient_id       TEXT NOT NULL UNIQUE REFERENCES patients(patient_id),
    hospital_id      TEXT NOT NULL REFERENCES hospitals(hospital_id),
    emergency_notes  TEXT NOT NULL,
    allergies        TEXT NOT NULL,
    medications      TEXT NOT NULL,
    conditions       TEXT NOT NULL,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL,
    CHECK (length(trim(summary_id)) > 0),
    CHECK (length(trim(emergency_notes)) > 0)
);

CREATE TABLE IF NOT EXISTS summary_access_bindings (
    grant_id     TEXT PRIMARY KEY REFERENCES summary_access_grants(grant_id) ON DELETE CASCADE,
    result_id    TEXT NOT NULL UNIQUE REFERENCES search_results(result_id),
    case_id      TEXT NOT NULL REFERENCES emergency_cases(case_id),
    candidate_id TEXT NOT NULL REFERENCES patients(patient_id),
    hospital_id  TEXT NOT NULL REFERENCES hospitals(hospital_id),
    created_at   TEXT NOT NULL,
    CHECK (length(trim(grant_id)) > 0),
    CHECK (length(trim(result_id)) > 0),
    CHECK (length(trim(case_id)) > 0),
    CHECK (length(trim(candidate_id)) > 0)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_active_reference_per_subject_modality
    ON biometric_references(patient_id, gallery_id, modality)
    WHERE status = 'active';

CREATE INDEX IF NOT EXISTS idx_patients_hospital_status
    ON patients(hospital_id, status);
CREATE INDEX IF NOT EXISTS idx_galleries_hospital_status
    ON galleries(hospital_id, status);
CREATE INDEX IF NOT EXISTS idx_references_scope
    ON biometric_references(gallery_id, modality, status);
CREATE INDEX IF NOT EXISTS idx_cases_hospital_status
    ON emergency_cases(hospital_id, status);
CREATE INDEX IF NOT EXISTS idx_results_case_created
    ON search_results(case_id, created_at);
CREATE INDEX IF NOT EXISTS idx_summary_bindings_result
    ON summary_access_bindings(result_id);

CREATE TRIGGER IF NOT EXISTS trg_patient_lifecycle
BEFORE UPDATE OF status ON patients
WHEN NOT (
    OLD.status = NEW.status OR
    (OLD.status = 'active' AND NEW.status IN ('suspended', 'deleted')) OR
    (OLD.status = 'suspended' AND NEW.status IN ('active', 'deleted'))
)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_PATIENT_LIFECYCLE');
END;

CREATE TRIGGER IF NOT EXISTS trg_reference_lifecycle
BEFORE UPDATE OF status ON biometric_references
WHEN NOT (
    OLD.status = NEW.status OR
    (OLD.status = 'active' AND NEW.status IN ('suspended', 'revoked', 'deleted')) OR
    (OLD.status = 'suspended' AND NEW.status IN ('active', 'revoked', 'deleted')) OR
    (OLD.status = 'revoked' AND NEW.status = 'deleted')
)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_REFERENCE_LIFECYCLE');
END;

CREATE TRIGGER IF NOT EXISTS trg_reference_scope_insert
BEFORE INSERT ON biometric_references
WHEN (SELECT hospital_id FROM patients WHERE patient_id = NEW.patient_id)
     IS NOT (SELECT hospital_id FROM galleries WHERE gallery_id = NEW.gallery_id)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_REFERENCE_SCOPE');
END;

CREATE TRIGGER IF NOT EXISTS trg_reference_scope_update
BEFORE UPDATE OF patient_id, gallery_id ON biometric_references
WHEN (SELECT hospital_id FROM patients WHERE patient_id = NEW.patient_id)
     IS NOT (SELECT hospital_id FROM galleries WHERE gallery_id = NEW.gallery_id)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_REFERENCE_SCOPE');
END;

CREATE TRIGGER IF NOT EXISTS trg_case_scope_insert
BEFORE INSERT ON emergency_cases
WHEN NEW.gallery_id IS NOT NULL AND
     (SELECT hospital_id FROM galleries WHERE gallery_id = NEW.gallery_id)
     IS NOT NEW.hospital_id
BEGIN
    SELECT RAISE(ABORT, 'INVALID_CASE_SCOPE');
END;

CREATE TRIGGER IF NOT EXISTS trg_case_scope_update
BEFORE UPDATE OF hospital_id, gallery_id ON emergency_cases
WHEN NEW.gallery_id IS NOT NULL AND
     (SELECT hospital_id FROM galleries WHERE gallery_id = NEW.gallery_id)
     IS NOT NEW.hospital_id
BEGIN
    SELECT RAISE(ABORT, 'INVALID_CASE_SCOPE');
END;

CREATE TRIGGER IF NOT EXISTS trg_case_lifecycle
BEFORE UPDATE OF status ON emergency_cases
WHEN NOT (
    OLD.status = NEW.status OR
    (OLD.status = 'open' AND NEW.status IN ('closed', 'cancelled'))
)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_CASE_LIFECYCLE');
END;

CREATE TRIGGER IF NOT EXISTS trg_result_scope
BEFORE INSERT ON search_results
WHEN (
    (SELECT hospital_id FROM emergency_cases WHERE case_id = NEW.case_id) IS NULL OR
    (SELECT hospital_id FROM galleries WHERE gallery_id = NEW.gallery_id) IS NULL OR
    (SELECT hospital_id FROM emergency_cases WHERE case_id = NEW.case_id) !=
        (SELECT hospital_id FROM galleries WHERE gallery_id = NEW.gallery_id) OR
    (SELECT case_id FROM search_authorizations WHERE authorization_id = NEW.authorization_id) != NEW.case_id OR
    (
        NEW.candidate_id IS NOT NULL AND
        (SELECT hospital_id FROM patients WHERE patient_id = NEW.candidate_id) !=
            (SELECT hospital_id FROM emergency_cases WHERE case_id = NEW.case_id)
    )
)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_RESULT_SCOPE');
END;

CREATE TRIGGER IF NOT EXISTS trg_summary_binding_scope_insert
BEFORE INSERT ON summary_access_bindings
WHEN (
    (SELECT decision FROM search_results WHERE result_id = NEW.result_id) != 'candidate' OR
    (SELECT candidate_id FROM search_results WHERE result_id = NEW.result_id) != NEW.candidate_id OR
    (SELECT case_id FROM search_results WHERE result_id = NEW.result_id) != NEW.case_id OR
    (SELECT hospital_id FROM emergency_cases WHERE case_id = NEW.case_id) != NEW.hospital_id OR
    (SELECT case_id FROM summary_access_grants WHERE grant_id = NEW.grant_id) != NEW.case_id OR
    (SELECT candidate_id FROM summary_access_grants WHERE grant_id = NEW.grant_id) != NEW.candidate_id
)
BEGIN
    SELECT RAISE(ABORT, 'INVALID_SUMMARY_BINDING');
END;

CREATE TRIGGER IF NOT EXISTS trg_summary_scope_insert
BEFORE INSERT ON medical_summaries
WHEN (SELECT hospital_id FROM patients WHERE patient_id = NEW.patient_id) != NEW.hospital_id
BEGIN
    SELECT RAISE(ABORT, 'INVALID_SUMMARY_SCOPE');
END;

CREATE TRIGGER IF NOT EXISTS trg_summary_scope_update
BEFORE UPDATE OF hospital_id, patient_id ON medical_summaries
WHEN (SELECT hospital_id FROM patients WHERE patient_id = NEW.patient_id) != NEW.hospital_id
BEGIN
    SELECT RAISE(ABORT, 'INVALID_SUMMARY_SCOPE');
END;
