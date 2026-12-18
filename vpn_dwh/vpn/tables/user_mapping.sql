CREATE TABLE vpn.user_mapping (
  user_id       BIGINT NOT NULL,
  remna_user_id BIGINT NOT NULL,

  CONSTRAINT user_mapping_pk  PRIMARY KEY (user_id,remna_user_id),
  CONSTRAINT mapping_user_fk  FOREIGN KEY (user_id) REFERENCES vpn.user_data(id)
)