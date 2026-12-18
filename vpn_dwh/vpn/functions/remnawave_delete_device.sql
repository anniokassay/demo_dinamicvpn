DROP FUNCTION IF EXISTS vpn.remnawave_delete_device(bigint, varchar);

-- Удаляет устройство пользователя в remnawave (POST /api/hwid/devices/delete) и в vpn.device,
-- после чего пересчитывает vpn.subscribe.device_paired.
-- Возвращает TRUE при успешном удалении, иначе FALSE (с RAISE WARNING).
CREATE OR REPLACE FUNCTION vpn.remnawave_delete_device(
  pi_user_id BIGINT,
  pi_hwid    VARCHAR
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
AS $function$
DECLARE
  v_panel_url     TEXT;
  v_api_key       TEXT;
  v_remna_user_id BIGINT;
  v_subscribe_id  BIGINT;
  v_resp          http_response;
  v_status        INT;
  v_paired        INT;
BEGIN
  SELECT
      (
        SELECT um.remna_user_id
          FROM vpn.user_mapping um
         WHERE um.user_id = d.user_id
         ORDER BY um.remna_user_id DESC
         LIMIT 1
      ),
      d.subscribe_id
    INTO v_remna_user_id, v_subscribe_id
    FROM vpn.device d
   WHERE d.hwid = pi_hwid
     AND d.user_id = pi_user_id;

  IF NOT FOUND THEN
    RAISE WARNING 'device % not found for user %', pi_hwid, pi_user_id;
    RETURN FALSE;
  END IF;

  IF v_remna_user_id IS NULL THEN
    RAISE WARNING 'no remnawave mapping for user %, cannot delete device %', pi_user_id, pi_hwid;
    RETURN FALSE;
  END IF;

  v_panel_url := current_setting('vpn.remna_panel_url', true);
  v_api_key   := current_setting('vpn.remna_api_key', true);

  IF v_panel_url IS NULL OR v_api_key IS NULL THEN
    RAISE WARNING 'remnawave is not configured, cannot delete device %', pi_hwid;
    RETURN FALSE;
  END IF;

  BEGIN
    v_resp := http((
      'POST',
      rtrim(v_panel_url, '/') || '/api/hwid/devices/delete',
      ARRAY[
        http_header('Authorization', 'Bearer ' || v_api_key)
      ],
      'application/json',
      json_build_object('userId', v_remna_user_id, 'hwid', pi_hwid)::text
    )::http_request);
    v_status := v_resp.status;
  EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'remnawave DELETE device % failed: %', pi_hwid, SQLERRM;
    RETURN FALSE;
  END;

  IF v_status < 200 OR v_status >= 300 THEN
    RAISE WARNING 'remnawave DELETE device % status %: %', pi_hwid, v_status, v_resp.content;
    RETURN FALSE;
  END IF;

  DELETE FROM vpn.device WHERE hwid = pi_hwid;

  SELECT COUNT(*)
    INTO v_paired
    FROM vpn.device
   WHERE subscribe_id = v_subscribe_id;

  UPDATE vpn.subscribe
     SET device_paired = v_paired
   WHERE id = v_subscribe_id;

  RETURN TRUE;
END;
$function$
;
