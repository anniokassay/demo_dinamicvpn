-- Удаляет просроченных временных пользователей из Remnawave (DELETE /api/users/{userId})
-- и помечает записи vpn.temp_user как очищенные. Использует расширение http и GUC-настройки
-- vpn.remna_panel_url / vpn.remna_api_key (как и остальные remnawave_* функции).
-- Планируется через pg_cron, напр.:
--   SELECT cron.schedule('cleanup_temp_users', '*/5 * * * *', 'SELECT vpn.cleanup_temp_users();');
CREATE OR REPLACE FUNCTION vpn.cleanup_temp_users()
RETURNS INT
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_panel_url TEXT := current_setting('vpn.remna_panel_url', true);
  v_api_key   TEXT := current_setting('vpn.remna_api_key', true);
  v_rec       RECORD;
  v_count     INT := 0;
BEGIN
  IF v_panel_url IS NULL OR v_api_key IS NULL THEN
    RAISE WARNING 'remnawave is not configured, skip temp cleanup';
    RETURN 0;
  END IF;

  FOR v_rec IN
    SELECT id, remna_user_id
      FROM vpn.temp_user
     WHERE NOT is_cleaned
       AND remna_user_id IS NOT NULL
       AND expire_ts < clock_timestamp() - INTERVAL '2 minutes'
     LIMIT 200
  LOOP
    BEGIN
      PERFORM http((
        'DELETE',
        rtrim(v_panel_url, '/') || '/api/users/' || v_rec.remna_user_id,
        ARRAY[
          http_header('Authorization', 'Bearer ' || v_api_key)
        ],
        NULL,
        NULL
      )::http_request);
    EXCEPTION WHEN OTHERS THEN
      RAISE WARNING 'remnawave DELETE temp user % failed: %', v_rec.remna_user_id, SQLERRM;
    END;

    UPDATE vpn.temp_user SET is_cleaned = TRUE WHERE id = v_rec.id;
    v_count := v_count + 1;
  END LOOP;

  RETURN v_count;
END;
$$;
