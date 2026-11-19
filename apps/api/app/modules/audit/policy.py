"""Version-one audit schema invariants; applied migrations contain frozen copies."""

METADATA_CHECK = """COALESCE(
    jsonb_typeof(metadata) = 'object'
    AND metadata ? 'changed_fields'
    AND metadata - ARRAY['changed_fields', 'reason_code']::text[] = '{}'::jsonb
    AND CASE WHEN jsonb_typeof(metadata->'changed_fields') = 'array' THEN
        jsonb_array_length(metadata->'changed_fields') <= 6
        AND metadata->'changed_fields' <@
            '["status","normalized_email","password","roles","branch_grants","permissions"]'::jsonb
        ELSE false END
    AND (NOT metadata ? 'reason_code' OR (
        jsonb_typeof(metadata->'reason_code') = 'string'
        AND metadata->>'reason_code' IN
            ('NOT_AUTHORIZED','NOT_AUTHENTICATED','INVALID_STATE','VALIDATION_FAILED')
    )), false)"""

ACTION_CHECK = (
    "action IN ('user.create','user.update','access.check','session.create',"
    "'session.refresh','session.revoke','session.reuse','dataset.upload','dataset.preview',"
    "'dataset.map','job.queue','dataset.validate','dataset.import','release.create','release.publish','release.validate','release.control')"
)
RESOURCE_CHECK = (
    "resource_type IN ('user','organization','branch','session',"
    "'dataset_version','dataset_mapping','job','quality_report','import_run','data_release','release_check','coverage_control')"
)

EVENT_CHECK = """COALESCE(
    (actor_kind = 'user' AND actor_id IS NOT NULL
        OR actor_kind IN ('system','anonymous') AND actor_id IS NULL)
    AND (action = 'access.check' AND outcome = 'denied' AND metadata ? 'reason_code'
        OR action IN ('user.create','user.update') AND outcome = 'succeeded'
            AND resource_type = 'user' AND actor_kind != 'anonymous'
            AND NOT metadata ? 'reason_code'
        OR action IN ('session.create','session.refresh','session.revoke','session.reuse')
            AND outcome = 'succeeded' AND resource_type = 'session'
            AND actor_kind != 'anonymous' AND branch_id IS NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action IN ('dataset.upload','dataset.preview') AND outcome = 'succeeded'
            AND resource_type = 'dataset_version' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'dataset.map' AND outcome = 'succeeded'
            AND resource_type = 'dataset_mapping' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'dataset.validate' AND outcome = 'succeeded'
            AND resource_type = 'quality_report' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'dataset.import' AND outcome = 'succeeded'
            AND resource_type = 'import_run' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action IN ('release.create','release.publish') AND outcome = 'succeeded'
            AND resource_type = 'data_release' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'release.validate' AND outcome = 'succeeded'
            AND resource_type = 'release_check' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'release.control' AND outcome = 'succeeded'
            AND resource_type = 'coverage_control' AND actor_kind = 'system'
            AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'job.queue' AND outcome = 'succeeded'
            AND resource_type = 'job' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb), false)"""
