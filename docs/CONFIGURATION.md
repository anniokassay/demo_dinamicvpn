# Конфигурация и секреты

В дереве репозитория нет токенов ботов, ключей API и паролей базы. Процессы читают окружение, функции PostgreSQL — параметры базы (`current_setting`). Образцы с пустыми значениями лежат рядом с кодом, заполненные файлы игнорируются git.

## Что куда кладётся

| Секрет | Куда |
| --- | --- |
| Токен Telegram-бота | `BOT_API_TOKEN` в окружении API и бота. Для уведомлений из SQL — GUC `vpn.telegram_bot_token` |
| Магазин и секрет ЮKassa | `YOOKASSA_ACCOUNT_ID`, `YOOKASSA_SECRET_KEY` |
| Пароль роли приложения | `DB_PASSWORD` |
| Ключ и URL панели Remnawave | `REMNA_API_KEY`, `REMNA_PANEL_URL` и те же значения в GUC `vpn.remna_api_key`, `vpn.remna_panel_url` |
| UUID сквадов панели | `REMNA_SQUAD_UUIDS` (JSON: `basic`, `high_priority`), `REMNA_TEMP_SQUAD_UUID` |
| Токен сообщества VK | `VK_BOT_TOKEN` |

Python-модули `FastAPI/dwh_config.py` и `tg_bot/config.py` только читают переменные. Записывать в них значения не нужно.

## Локальный запуск

Нужны PostgreSQL с расширениями `http` (`pgsql-http`) и, для ночного списания, `pg_cron`, а также Python 3.11+.

```bash
cp scripts/server/env.example scripts/server/.env
# заполнить scripts/server/.env

bash scripts/server/install.sh
```

Порядок SQL, из каталога `vpn_dwh`:

1. `roles.example.sql` — роли без паролей; пароль задать локально через `ALTER ROLE`.
2. `schemas.sql` — схемы `vpn` и `dict`. Схему `tech` создаёт следующий скрипт уведомлений.
3. Таблицы из `vpn/tables/` в порядке `vpn/init/tables.sql`.
4. `vpn/dict/payment_type.sql`, затем функции из `vpn/init/functions.sql`.
5. Триггеры из `vpn/init/triggers.sql`.
6. `vpn/data/tariff.sql` и `vpn/materialized_views/referal_rating.sql`.
7. `tech/functions/send_telegram_message.sql`.
8. Раскомментировать и выполнить локально `vpn/init/settings.example.sql`.

Списки `.ir` в `vpn/init/` — порядок загрузки для внутреннего прогонщика скриптов. Каждый файл при этом остаётся обычным SQL и применяется отдельно через `psql -f`.

```bash
bash scripts/server/run_all.sh
```

API слушает `127.0.0.1:8000`. Наружу его выпускает nginx. Webhook ЮKassa: `POST /webhook/yookassa`. Запрос с localhost считается пришедшим через локальный прокси; прямой адрес проверяется списком IP ЮKassa.

Юниты systemd — `services/vpn-api_service.md` и `services/vpn-bot_service.md`. Оба читают `/opt/py_bots/.env`, токен в текст юнита не вписывается.

## Перед публичным показом

Текущие исходники секрет не содержат. История git — содержит.

На `origin/main` достижим начальный файл `vpn_dwh/users.sql`. В актуальном дереве его нет, в `.gitignore` он закрыт, но по хешу старого коммита файл по-прежнему читается. В нём были пароли ролей `vpn_admin`, `tgbot` и `tguser`.

Идентификатор временного сквада панели раньше стоял прямо в `FastAPI/remna_api.py`. В рабочем дереве его заменило чтение `REMNA_TEMP_SQUAD_UUID`. В уже запушенной истории файла старое значение остаётся.

Пока эта история доступна на GitHub, репозиторий нельзя считать очищенным для публичной демонстрации. Нужны два независимых действия:

1. Сменить пароли ролей `vpn_admin`, `tgbot` и `tguser`, если эти роли ещё существуют. Заодно сменить ключ панели, токен Telegram-бота, секрет ЮKassa и токен VK: они жили в локальных конфигах вне git, и их лучше не оставлять прежними после подготовки публичной копии.
2. Отдать наружу новое дерево без родительской истории. Обычный `git push` в текущий `main` старые объекты не удаляет. Публичная копия — новый репозиторий либо ветка без родителей. Переписывание уже запушенного `main` затрагивает всех, у кого есть клон, и делается только отдельным решением.

Каталог `graphify-out/` содержит абсолютные пути машины, на которой собирался граф. Он в `.gitignore` и в демонстрационное дерево не входит. Если каталог всё ещё в индексе, его снимают с учёта, не удаляя с диска:

```bash
git rm -r --cached graphify-out
```
