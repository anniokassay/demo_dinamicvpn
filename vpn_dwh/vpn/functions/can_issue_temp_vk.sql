-- Можно ли выдать временный доступ этому VK-пользователю.
-- Не более 1 выдачи за календарные сутки (Europe/Moscow).
CREATE OR REPLACE FUNCTION vpn.can_issue_temp_vk(
  pi_vk_user_id BIGINT
)
RETURNS BOOLEAN
LANGUAGE sql
SECURITY DEFINER
AS $$
  SELECT COALESCE(COUNT(*), 0) < 1
    FROM vpn.temp_user
   WHERE vk_user_id = pi_vk_user_id
     AND created_ts >= (date_trunc('day', clock_timestamp() AT TIME ZONE 'Europe/Moscow') AT TIME ZONE 'Europe/Moscow');
$$;
