DROP FUNCTION IF EXISTS vpn.remnawave_update_expire(bigint, timestamptz);
DROP FUNCTION IF EXISTS vpn.remnawave_update_expire(bigint, timestamptz, integer);

/*
SELECT vpn.remnawave_update_expire(um.remna_user_id, CASE  WHEN s.expire_ts < NOW() THEN NOW() + INTERVAL '1 minute' ELSE s.expire_ts END, s.device_limit)
  FROM vpn.subscribe s 
  JOIN vpn.user_mapping um ON um.user_id = s.user_id
*/



-- Remnawave 3.4.4: PATCH /api/users с numeric id.
-- Обновляет expireAt и опционально hwidDeviceLimit (лимит устройств в панели).
CREATE OR REPLACE FUNCTION vpn.remnawave_update_expire(
  pi_remna_user_id      bigint,
  pi_expire_ts          timestamp with time zone,
  pi_hwid_device_limit  integer DEFAULT NULL
)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
AS $function$
DECLARE
  v_panel_url  TEXT;
  v_api_key    TEXT;
  v_expire_at  TEXT;
  v_payload    JSONB;
  v_patch_resp RECORD;
BEGIN
  v_panel_url := current_setting('vpn.remna_panel_url', true);
  v_api_key   := current_setting('vpn.remna_api_key', true);

  IF v_panel_url IS NULL OR v_api_key IS NULL THEN
    RAISE WARNING 'remnawave is not configured (vpn.remna_panel_url / vpn.remna_api_key), skip user %',
      pi_remna_user_id;
    RETURN;
  END IF;

  -- pgsql-http forbids Content-Type in headers; pass it as http_request.content_type.
  v_expire_at := to_char(pi_expire_ts AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') || 'Z';
  v_payload := jsonb_build_object('id', pi_remna_user_id, 'expireAt', v_expire_at);
  IF pi_hwid_device_limit IS NOT NULL THEN
    v_payload := v_payload || jsonb_build_object('hwidDeviceLimit', pi_hwid_device_limit);
  END IF;

  SELECT r.status, r.content::jsonb AS body
    INTO v_patch_resp
    FROM http((
      'PATCH',
      rtrim(v_panel_url, '/') || '/api/users',
      ARRAY[
        http_header('Authorization', 'Bearer ' || v_api_key)
      ],
      'application/json',
      v_payload::text
    )::http_request) r;

  IF v_patch_resp.status < 200 OR v_patch_resp.status >= 300 THEN
    RAISE WARNING 'remnawave PATCH user % failed with status %: %',
      pi_remna_user_id, v_patch_resp.status, v_patch_resp.body;
  END IF;
END;
$function$
;
