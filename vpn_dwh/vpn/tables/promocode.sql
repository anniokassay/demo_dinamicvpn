CREATE TABLE vpn.promocode (
  id          BIGINT       NOT NULL,
  promo_name  VARCHAR(64)  NOT NULL,
  max_uses    INT          NOT NULL,
  stock       INT          NOT NULL,
  is_active   BOOLEAN      NOT NULL DEFAULT FALSE,
  created_ts  TIMESTAMPTZ  NOT NULL DEFAULT clock_timestamp(),

  CONSTRAINT promocode_pk PRIMARY KEY (id)
);