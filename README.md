# fc-elevator external uptime probe

Внешний HTTP-пробник для `https://fc-elevator.ru/health/`, запускаемый из
GitHub Actions (вне домашней сети владельца и сети хостинга).

- Расписание: каждые 5 минут (`*/5 * * * *`) + ручной запуск.
- Успех: HTTP 200 и JSON `status == "ok"`.
- Алерт в Telegram после 2 неудачных проверок подряд.
- Уведомление о восстановлении после перехода `down -> up`.
- Состояние — `state.json`; коммитится только при изменении (или heartbeat
  раз в 6 дней, чтобы GitHub не отключил расписание за неактивность).
- Токен бота и chat_id хранятся только в GitHub Actions secrets:
  `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.
- Исходники приложения здесь не лежат; репозиторий только для мониторинга.

Ручной запуск:

```powershell
gh workflow run probe.yml --repo kam98789/fc-elevator-uptime
gh run list --repo kam98789/fc-elevator-uptime --workflow=probe.yml --limit 3
```
