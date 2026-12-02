-- Review runtime has intentionally narrow table grants. The research trigger must
-- read the linked record and write its archival event with the migration owner's
-- rights, without granting the runtime broad access to participants' records.
ALTER FUNCTION app_service.participation_capture() SECURITY DEFINER;
ALTER FUNCTION app_service.participation_capture() SET search_path TO pg_catalog, app_service, pg_temp;
REVOKE ALL ON FUNCTION app_service.participation_capture() FROM PUBLIC;
