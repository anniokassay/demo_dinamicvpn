CREATE OR REPLACE FUNCTION vpn.get_referal_info(
  pi_user_id  BIGINT
)
RETURNS TABLE (
  place         BIGINT,
  tg_user_name  VARCHAR(256),
  referal_count BIGINT,
  referal_url   VARCHAR(256)
)
LANGUAGE SQL
SECURITY DEFINER
AS
$$
WITH user_row AS (
  SELECT COALESCE(r.place, 999) AS place,
         u.telegram_username AS tg_user_name,
         COALESCE(r.referal_count, 0) AS referal_count,
         CASE
           WHEN EXISTS (
             SELECT 1
               FROM vpn.subscribe s
              WHERE s.user_id = u.id
                AND s.status = 'active'
           )
           THEN u.referal_url
           ELSE NULL
         END AS referal_url
    FROM vpn.user_data u
    LEFT JOIN vpn.referal_rating r ON r.user_id = u.id
   WHERE u.id = pi_user_id
),
top_rows AS (
  SELECT r.place,
         r.tg_user_name,
         r.referal_count,
         NULL::VARCHAR(256) AS referal_url
    FROM vpn.referal_rating r
   WHERE r.user_id <> pi_user_id
   ORDER BY r.place
   LIMIT 10
)
SELECT place, tg_user_name, referal_count, referal_url FROM user_row
UNION ALL
SELECT place, tg_user_name, referal_count, referal_url FROM top_rows;
$$;
