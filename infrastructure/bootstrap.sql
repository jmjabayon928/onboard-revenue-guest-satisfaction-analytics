-- Administrative bootstrap only. No production warehouse objects are created.
REVOKE ALL ON SCHEMA public FROM public;

CREATE SCHEMA IF NOT EXISTS foundation;
CREATE TABLE IF NOT EXISTS foundation.identity (
    environment text PRIMARY KEY CHECK (environment IN ('ci-small', 'release-full'))
);
REVOKE ALL ON SCHEMA foundation FROM public;
REVOKE ALL ON TABLE foundation.identity FROM public;
GRANT USAGE ON SCHEMA foundation TO aurelia_pipeline;
GRANT SELECT ON TABLE foundation.identity TO aurelia_pipeline;
REVOKE ALL ON SCHEMA foundation FROM aurelia_bi;
REVOKE ALL ON TABLE foundation.identity FROM aurelia_bi;

CREATE SCHEMA IF NOT EXISTS raw AUTHORIZATION aurelia_pipeline;
CREATE SCHEMA IF NOT EXISTS staging AUTHORIZATION aurelia_pipeline;
CREATE SCHEMA IF NOT EXISTS intermediate AUTHORIZATION aurelia_pipeline;
CREATE SCHEMA IF NOT EXISTS marts AUTHORIZATION aurelia_pipeline;
CREATE SCHEMA IF NOT EXISTS control AUTHORIZATION aurelia_pipeline;

REVOKE ALL ON SCHEMA raw, staging, intermediate, marts, control FROM public;
REVOKE ALL ON SCHEMA raw, staging, intermediate, control FROM aurelia_bi;
GRANT USAGE ON SCHEMA marts TO aurelia_bi;

-- The only published relation in this phase is non-sensitive target metadata.
CREATE OR REPLACE VIEW marts.foundation_environment AS
SELECT environment FROM foundation.identity;
REVOKE ALL ON TABLE marts.foundation_environment FROM public;
GRANT SELECT ON TABLE marts.foundation_environment TO aurelia_pipeline, aurelia_bi;
