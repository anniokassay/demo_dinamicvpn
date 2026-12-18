DROP TRIGGER IF EXISTS trg_user_data_referal_bonus ON vpn.user_data;

-- Активация реферала: пригласившему +1 день к подписке.
CREATE TRIGGER trg_user_data_referal_bonus
  AFTER UPDATE OF status ON vpn.user_data
  FOR EACH ROW
  WHEN (OLD.status = 'referal_new' AND NEW.status = 'active')
  EXECUTE FUNCTION vpn.trg_user_data_referal_bonus();
