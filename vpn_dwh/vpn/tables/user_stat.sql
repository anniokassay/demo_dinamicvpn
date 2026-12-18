CREATE TABLE vpn.user_stat (
  user_id               BIGINT        NOT NULL,
  total_days_subs       INT           NOT NULL,
  total_time_connected  TIME          NOT NULL,
  avg_traffic_used      NUMERIC(20,2) NOT NULL,
  avg_device_active     NUMERIC(20,2) NOT NULL,
  
  CONSTRAINT user_stat_user_data_fk  FOREIGN KEY (user_id) REFERENCES vpn.user_data(id)
);

CREATE INDEX user_stat_user_idx ON vpn.user_stat(user_id);