-- Administrative bootstrap only. No production warehouse objects are created.
REVOKE ALL ON SCHEMA public FROM PUBLIC;

CREATE SCHEMA IF NOT EXISTS foundation;
CREATE TABLE IF NOT EXISTS foundation.identity (
    environment text PRIMARY KEY CHECK (environment IN ('ci-small', 'release-full'))
);
REVOKE ALL ON SCHEMA foundation FROM PUBLIC;
REVOKE ALL ON TABLE foundation.identity FROM PUBLIC;
GRANT USAGE ON SCHEMA foundation TO aurelia_pipeline, aurelia_bi;
GRANT SELECT ON TABLE foundation.identity TO aurelia_pipeline, aurelia_bi;

CREATE SCHEMA IF NOT EXISTS raw AUTHORIZATION aurelia_pipeline;
CREATE SCHEMA IF NOT EXISTS staging AUTHORIZATION aurelia_pipeline;
CREATE SCHEMA IF NOT EXISTS intermediate AUTHORIZATION aurelia_pipeline;
CREATE SCHEMA IF NOT EXISTS marts AUTHORIZATION aurelia_pipeline;
CREATE SCHEMA IF NOT EXISTS control AUTHORIZATION aurelia_pipeline;

REVOKE ALL ON SCHEMA raw, staging, intermediate, marts, control FROM PUBLIC;
REVOKE ALL ON SCHEMA raw, staging, intermediate, control FROM aurelia_bi;
GRANT USAGE ON SCHEMA marts TO aurelia_bi;
