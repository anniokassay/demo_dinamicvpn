DROP MATERIALIZED VIEW IF EXISTS vpn.referal_rating;

CREATE MATERIALIZED VIEW vpn.referal_rating
AS 
SELECT u.id                                   AS user_id,
       u.telegram_username                    AS tg_user_name,
       COUNT(1)                               AS referal_count,
       ROW_NUMBER() OVER (ORDER BY COUNT(1) DESC) AS place
  FROM vpn.user_data ref 
  JOIN vpn.user_data u 
    ON u.id = ref.ref_user_id 
   AND ref.status <> 'referal_new' 
   AND date_trunc('month', ref.created_ts) = date_trunc('month', current_date)
 WHERE ref.ref_user_id IS NOT NULL
 GROUP BY 1,2
 ORDER BY 4;

CREATE UNIQUE INDEX IF NOT EXISTS referal_rating_user_id_idx ON vpn.referal_rating (user_id);