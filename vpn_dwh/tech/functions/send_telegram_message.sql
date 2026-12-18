CREATE SCHEMA IF NOT EXISTS tech;

-- Уведомление пользователю из биллинговой функции.
-- Токен бота: current_setting('vpn.telegram_bot_token'). В тело функции его не вшивают.
-- Нет токена или панель HTTP вернула не 2xx — предупреждение, проводка баланса не откатывается.
-- Обрыв соединения http() прерывает оператор так же, как вызов remnawave_*.

CREATE OR REPLACE FUNCTION tech.send_telegram_message(
  pi_telegram_id       BIGINT,
  pi_telegram_username TEXT,
  pi_text              TEXT
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
AS $function$
DECLARE
  v_token TEXT;
  v_resp  RECORD;
BEGIN
  v_token := current_setting('vpn.telegram_bot_token', true);

  IF v_token IS NULL OR btrim(v_token) = '' THEN
    RAISE WARNING 'telegram is not configured (vpn.telegram_bot_token), skip user %',
      pi_telegram_id;
    RETURN;
  END IF;

  SELECT r.status, r.content
    INTO v_resp
    FROM http((
      'POST',
      'https://api.telegram.org/bot' || v_token || '/sendMessage',
      ARRAY[]::http_header[],
      'application/json',
      jsonb_build_object(
        'chat_id', pi_telegram_id,
        'text', pi_text
      )::text
    )::http_request) r;

  IF v_resp.status < 200 OR v_resp.status >= 300 THEN
    RAISE WARNING 'telegram sendMessage to % (%) failed with status %',
      pi_telegram_id, pi_telegram_username, v_resp.status;
  END IF;
END;
$function$;
