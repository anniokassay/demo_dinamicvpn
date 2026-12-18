"""Статические тексты и параметры Telegram-бота."""
from zoneinfo import ZoneInfo

SUPPORT_URL = "https://t.me/dinamicvpn?direct"
VIDEO_GUIDE_URL = "https://vk.ru/clip34796136_456239997?c=1"
TRIAL_DAYS = 3
INSTRUCTION_TEXT = (
    "📱 <b>Инструкция по настройке подключения с помощью подписки</b>\n\n"
    "1. Выберите тарифный план и оплатите подписку\n"
    "2. Дождитесь сообщения от бота с ссылкой на подписку\n"
    "3. Нажмите «Скопировать ссылку» в сообщении бота\n"
    "4. Установите приложение:\n"
    "• INCY "
    "(<a href=\"https://play.google.com/store/apps/details?id=llc.itdev.incy&pcampaignid=web_share\">Android</a> | "
    "<a href=\"https://apps.apple.com/us/app/incy/id6756943388?l=ru\">iPhone</a>)\n"
    "• Happ <a href=\"https://github.com/Happ-proxy/happ-desktop/releases/latest/download/setup-Happ.x64.exe\">PC</a> / <a href=\"https://play.google.com/store/apps/details?id=com.happproxy\">Android</a> / <a href=\"https://apps.apple.com/us/app/happ-proxy-utility/id6504287215\">iPhone</a>\n"  
    "• V2RayTun <a href=\"https://github.com/LXST-CODE/v2RayTun/releases\">PC</a> / <a href=\"https://play.google.com/store/apps/details?id=com.v2raytun.android\">Android</a> / <a href=\"https://apps.apple.com/us/app/v2raytun/id6476628951\">iPhone</a>\n"   
    "5. Вставьте ссылку подписки в приложении\n"
    "6. VPN успешно подключится\n"
    "Приложения также доступны на IOS, smartTV\n"
    f"🎬 Видео-инструкция: {VIDEO_GUIDE_URL}"
)
INSTRUCTION_ACCESS_TEXT = (
    "🛒 <b>Инструкция по доступу к Ozon, Wildberries, Госуслугам, VK и др.</b>\n"
    "<b>• INCY </b>\n"
    "Настройки -> Прокси по приложениям -> Обход \n\n"
    "<b>• Happ </b>\n\n"
    "Настройки (левый верхний угол) -> Прокси для выбранных приложений -> ОБХОД \n\n"
    "<b>• V2RayTun </b>\n"
    "Настройки (нижняя панель) -> Прокси для выбранных приложений -> ОБХОД \n\n"
    "• Выберите приложения, которые ругаются на включенный VPN"
)
DAYS_PER_MONTH = 30
TOPUP_OPTIONS = (
    (30, 1, "30 дней"),
    (62, 2, "62 дня"),
    (98, 3, "98 дней"),
    (200, 6, "200 дней"),
    (420, 12, "420 дней"),
)

DISPLAY_TZ = ZoneInfo("Europe/Moscow")
COPY_TEXT_LIMIT = 256
COPY_LINK_BUTTON = "Скопировать ссылку"

NO_USER_TEXT = "Нажмите /start для начала работы."
