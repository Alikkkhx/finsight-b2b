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

EVENT_CHECK = """COALESCE(
    (actor_kind = 'user' AND actor_id IS NOT NULL
        OR actor_kind IN ('system','anonymous') AND actor_id IS NULL)
    AND (action = 'access.check' AND outcome = 'denied' AND metadata ? 'reason_code'
        OR action IN ('user.create','user.update') AND outcome = 'succeeded'
            AND resource_type = 'user' AND actor_kind != 'anonymous'
            AND NOT metadata ? 'reason_code'), false)"""
