-- Existing incidents belong only to the original local sandbox.
ALTER TABLE incident ADD COLUMN IF NOT EXISTS workspace text NOT NULL DEFAULT 'local';
CREATE INDEX IF NOT EXISTS workspace_history ON incident(workspace,id DESC) WHERE started;

DO $$
DECLARE child text;
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='deucalion_request') THEN
        CREATE ROLE deucalion_request NOLOGIN NOINHERIT NOBYPASSRLS;
    END IF;
    IF EXISTS (SELECT FROM pg_roles WHERE rolname='deucalion_request'
               AND (rolsuper OR rolbypassrls OR rolcanlogin)) THEN
        RAISE EXCEPTION 'Unsafe request role';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_policy WHERE polrelid='incident'::regclass AND polname='workspace_access') THEN
        CREATE POLICY workspace_access ON incident TO deucalion_request
            USING (workspace=current_setting('deucalion.workspace',true));
    END IF;
    FOREACH child IN ARRAY ARRAY['sample','run_event','receipts'] LOOP
        IF NOT EXISTS (SELECT FROM pg_policy WHERE polrelid=child::regclass AND polname='workspace_access') THEN
            EXECUTE format('CREATE POLICY workspace_access ON %I TO deucalion_request
                USING (EXISTS (SELECT FROM incident i WHERE i.id=%I.incident))',child,child);
        END IF;
    END LOOP;
END $$;

ALTER TABLE incident ENABLE ROW LEVEL SECURITY;
ALTER TABLE sample ENABLE ROW LEVEL SECURITY;
ALTER TABLE run_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE receipts ENABLE ROW LEVEL SECURITY;
GRANT USAGE ON SCHEMA public TO deucalion_request;
GRANT SELECT ON incident, sample, run_event, receipts TO deucalion_request;
GRANT INSERT (fingerprint,opened,workspace,scenario), UPDATE (started,fingerprint,state,decision) ON incident TO deucalion_request;
GRANT INSERT ON run_event TO deucalion_request;
GRANT USAGE ON SEQUENCE incident_id_seq,run_event_id_seq TO deucalion_request;
