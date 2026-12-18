-- DROP FUNCTION vpn.remnawave_sync_devices(int8);

-- Синхронизирует устройства пользователей из remnawave (HWID devices) в таблицу vpn.device:
--   * для каждой активной подписки получает список HWID-устройств по remna_user_id;
--   * добавляет новые устройства, обновляет существующие (UPSERT по hwid);
--   * удаляет из vpn.device устройства, которых больше нет в remnawave;
--   * пересчитывает vpn.subscribe.device_paired (фактическое число устройств).
-- pi_user_id = NULL -> синхронизировать всех активных пользователей, иначе только указанного.
CREATE OR REPLACE FUNCTION vpn.remnawave_sync_devices(pi_user_id BIGINT DEFAULT NULL)
RETURNS TABLE (
  user_id         BIGINT,
  subscribe_id    BIGINT,
  remna_user_id   BIGINT,
  device_limit    INT,
  device_paired   INT,
  devices_added   INT,
  devices_updated INT,
  devices_removed INT,
  over_limit      BOOLEAN
)
LANGUAGE plpgsql
SECURITY DEFINER
AS $function$
DECLARE
  v_panel_url   TEXT;
  v_api_key     TEXT;
  v_headers     http_header[];
  v_row         RECORD;
  v_resp        http_response;
  v_uuid        TEXT;
  v_status      INT;
  v_body        JSONB;
  v_devices     JSONB;
  v_dev         JSONB;
  v_hwid        TEXT;
  v_hwids       TEXT[];
  v_existed     BOOLEAN;
  v_added       INT;
  v_updated     INT;
  v_removed     INT;
  v_paired      INT;
BEGIN
  v_panel_url := current_setting('vpn.remna_panel_url', true);
  v_api_key   := current_setting('vpn.remna_api_key', true);

  IF v_panel_url IS NULL OR v_api_key IS NULL THEN
    RAISE WARNING 'remnawave is not configured (vpn.remna_panel_url / vpn.remna_api_key), skip device sync';
    RETURN;
  END IF;

  v_headers := ARRAY[
    http_header('Authorization', 'Bearer ' || v_api_key)
  ];

  FOR v_row IN
    SELECT
      s.id           AS subscribe_id,
      s.user_id      AS user_id,
      s.device_limit AS device_limit,
      (
        SELECT um.remna_user_id
          FROM vpn.user_mapping um
         WHERE um.user_id = s.user_id
         ORDER BY um.remna_user_id DESC
         LIMIT 1
      ) AS remna_user_id
    FROM vpn.subscribe s
   WHERE s.status = 'active'
     AND (pi_user_id IS NULL OR s.user_id = pi_user_id)
  LOOP
    IF v_row.remna_user_id IS NULL THEN
      RAISE WARNING 'no remnawave mapping for user %, skip', v_row.user_id;
      CONTINUE;
    END IF;

    -- Remnawave 3.x больше не отдаёт user.uuid; колонка remna_user_uuid остаётся UUID.
    v_uuid := md5(v_row.remna_user_id::text)::uuid::text;

    -- 1) получить HWID-устройства пользователя
    BEGIN
      v_resp := http((
        'GET',
        rtrim(v_panel_url, '/') || '/api/hwid/devices/' || v_row.remna_user_id,
        v_headers,
        NULL,
        NULL
      )::http_request);
      v_status := v_resp.status;
      v_body   := v_resp.content::jsonb;
    EXCEPTION WHEN OTHERS THEN
      RAISE WARNING 'remnawave GET devices for % failed: %', v_row.remna_user_id, SQLERRM;
      CONTINUE;
    END;

    IF v_status < 200 OR v_status >= 300 THEN
      RAISE WARNING 'remnawave GET devices % status %: %', v_row.remna_user_id, v_status, v_body;
      CONTINUE;
    END IF;

    -- поддерживаем оба формата ответа: {response:{devices:[...]}} и {response:[...]}
    v_devices := COALESCE(v_body #> '{response,devices}', v_body #> '{response}');
    IF v_devices IS NULL OR jsonb_typeof(v_devices) <> 'array' THEN
      v_devices := '[]'::jsonb;
    END IF;

    v_added   := 0;
    v_updated := 0;
    v_removed := 0;
    v_paired  := 0;
    v_hwids   := ARRAY[]::TEXT[];

    -- мутации БД изолируем в подтранзакции: сбой по одному пользователю
    -- не должен прерывать синхронизацию остальных
    BEGIN
      -- 3) UPSERT каждого устройства
      FOR v_dev IN SELECT value FROM jsonb_array_elements(v_devices)
      LOOP
        v_hwid := v_dev ->> 'hwid';
        CONTINUE WHEN v_hwid IS NULL;
        v_hwids := array_append(v_hwids, v_hwid);

        SELECT EXISTS (SELECT 1 FROM vpn.device d WHERE d.hwid = v_hwid)
          INTO v_existed;

        INSERT INTO vpn.device (
          hwid, remna_user_uuid, user_id, subscribe_id,
          device_name, platform, os_version, device_model, user_agent,
          last_activity_ts, created_ts, updated_ts
        )
        VALUES (
          v_hwid,
          v_uuid::uuid,
          v_row.user_id,
          v_row.subscribe_id,
          COALESCE(v_dev ->> 'deviceModel', v_dev ->> 'platform', 'unknown'),
          v_dev ->> 'platform',
          v_dev ->> 'osVersion',
          v_dev ->> 'deviceModel',
          v_dev ->> 'userAgent',
          NULLIF(v_dev ->> 'updatedAt', '')::timestamptz,
          clock_timestamp(),
          clock_timestamp()
        )
        ON CONFLICT (hwid) DO UPDATE SET
          remna_user_uuid  = EXCLUDED.remna_user_uuid,
          user_id          = EXCLUDED.user_id,
          subscribe_id     = EXCLUDED.subscribe_id,
          device_name      = EXCLUDED.device_name,
          platform         = EXCLUDED.platform,
          os_version       = EXCLUDED.os_version,
          device_model     = EXCLUDED.device_model,
          user_agent       = EXCLUDED.user_agent,
          last_activity_ts = EXCLUDED.last_activity_ts,
          updated_ts       = clock_timestamp();

        IF v_existed THEN
          v_updated := v_updated + 1;
        ELSE
          v_added := v_added + 1;
        END IF;
      END LOOP;

      -- 4) удалить устройства, которых больше нет в remnawave
      DELETE FROM vpn.device d
       WHERE d.subscribe_id = v_row.subscribe_id
         AND NOT (d.hwid = ANY (v_hwids));
      GET DIAGNOSTICS v_removed = ROW_COUNT;

      -- 5) пересчитать число привязанных устройств
      SELECT COUNT(*)
        INTO v_paired
        FROM vpn.device d
       WHERE d.subscribe_id = v_row.subscribe_id;

      UPDATE vpn.subscribe
         SET device_paired = v_paired
       WHERE id = v_row.subscribe_id;
    EXCEPTION WHEN OTHERS THEN
      RAISE WARNING 'device sync for user % failed: %', v_row.user_id, SQLERRM;
      CONTINUE;
    END;

    user_id         := v_row.user_id;
    subscribe_id    := v_row.subscribe_id;
    remna_user_id   := v_row.remna_user_id;
    device_limit    := v_row.device_limit;
    device_paired   := v_paired;
    devices_added   := v_added;
    devices_updated := v_updated;
    devices_removed := v_removed;
    over_limit      := v_paired > v_row.device_limit;
    RETURN NEXT;
  END LOOP;
END;
$function$
;
