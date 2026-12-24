# fc-elevator external uptime probe

Внешний HTTP-пробник для `https://fc-elevator.ru/health/`, запускаемый из
GitHub Actions (вне домашней сети владельца и сети хостинга).

- Расписание: каждые 5 минут (`*/5 * * * *`) + ручной запуск.
- Успех: HTTP 200 и JSON `status == "ok"`.
- После 2 неудачных проверок подряд создаётся GitHub issue, назначенное
  `kam98789` (GitHub пришлёт уведомление на аккаунт); при восстановлении
  добавляется комментарий и issue закрывается. Это резервный канал, потому
  что Telegram-настройки в проекте пустые.
- Состояние — `state.json`; коммитится только при изменении (или heartbeat
  раз в 6 дней, чтобы GitHub не отключил расписание за неактивность).
- Секретов в репозитории нет: используется встроенный `GITHUB_TOKEN`
  workflow с `contents: write` и `issues: write`.
- Исходники приложения здесь не лежат; репозиторий только для мониторинга.

Ручной запуск:

```powershell
gh workflow run probe.yml --repo kam98789/fc-elevator-uptime
gh run list --repo kam98789/fc-elevator-uptime --workflow=probe.yml --limit 3
```
