#!/usr/bin/env python3
"""Внешний HTTP-пробник для fc-elevator.ru/health/ из GitHub Actions.

Публикует /health/ не из сети пользователя и не с сервера хостинга.
Состояние хранится в state.json (коммитится workflow только при изменении
или раз в 6 дней как heartbeat). Уведомления отправляются в Telegram
через уже настроенного бота проекта.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path


URL = (os.environ.get("PROBE_URL") or "").strip() or "https://fc-elevator.ru/health/"
STATE_PATH = Path(os.environ.get("STATE_PATH", "state.json"))
FAILURE_THRESHOLD = 2
HEARTBEAT_DAYS = 6


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(value: datetime | None = None) -> str:
    return (value or _now()).isoformat().replace("+00:00", "Z")


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def probe() -> dict:
    started = time.perf_counter()
    status: int | None = None
    error = ""
    body_ok = False
    try:
        request = urllib.request.Request(
            URL, headers={"User-Agent": "fc-elevator-github-uptime-probe/1.0"}
        )
        with urllib.request.urlopen(request, timeout=25) as response:
            status = response.status
            raw = response.read(65536)
            try:
                data = json.loads(raw)
                body_ok = isinstance(data, dict) and data.get("status") == "ok"
            except (ValueError, TypeError):
                body_ok = False
    except urllib.error.HTTPError as exc:
        status = exc.code
        error = f"HTTP {status}"
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
    return {
        "ok": status == 200 and body_ok,
        "status": status,
        "error": error,
        "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 1),
    }


def _github_request(method: str, path: str, payload: dict | None = None) -> dict:
    """Вызов GitHub Issues API от GITHUB_TOKEN workflow."""
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    repository = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if not token or not repository:
        raise RuntimeError("GITHUB_TOKEN / GITHUB_REPOSITORY не заданы")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repository}{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "fc-elevator-github-uptime-probe/1.0",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        raw = response.read()
    return json.loads(raw) if raw else {}


def main() -> None:
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            state = {}
    except (OSError, ValueError):
        state = {}

    old_state = json.loads(json.dumps(state))
    previous_status = str(state.get("status") or "unknown")
    failures = int(state.get("consecutive_failures") or 0)
    result = probe()
    now = _now()
    now_text = _iso(now)
    assignee = os.environ.get("ALERT_ASSIGNEE", "").strip()
    detail = f"HTTP {result['status']}" if result["status"] is not None else result["error"]
    if not result["ok"]:
        detail = f"{detail}; {result['error']}".strip("; ")

    if result["ok"]:
        failures = 0
        new_status = "up"
        if previous_status == "down":
            down_since = _parse_iso(state.get("down_since"))
            since_text = f" с {_iso(down_since)}" if down_since else ""
            recovery_text = (
                f"🟢 /health/ снова отвечает 200 "
                f"({result['elapsed_ms']:.0f} мс). Недоступность{since_text} UTC "
                f"завершилась. Время проверки: {now_text}. "
                f"Внешний пробник GitHub Actions."
            )
            issue_number = state.get("issue_number")
            if issue_number:
                _github_request("POST", f"/issues/{issue_number}/comments", {"body": recovery_text})
                _github_request("PATCH", f"/issues/{issue_number}", {"state": "closed"})
            state.pop("down_since", None)
            state.pop("issue_number", None)
            state.pop("issue_url", None)
    else:
        failures = min(failures + 1, FAILURE_THRESHOLD)
        new_status = previous_status
        if failures >= FAILURE_THRESHOLD:
            new_status = "down"
            if previous_status != "down":
                state["down_since"] = now_text
                body = (
                    f"Внешний HTTP-пробник (GitHub Actions, вне домашней сети и сети "
                    f"хостинга) не может проверить `https://fc-elevator.ru/health/`.\n\n"
                    f"- Результат: `{detail}`\n"
                    f"- Неудачных проверок подряд: **{failures}**\n"
                    f"- Время: `{now_text}` UTC\n\n"
                    f"Следующие проверки идут каждые 5 минут; при восстановлении "
                    f"issue будет закрыто."
                )
                issue_payload: dict = {
                    "title": f"🔴 fc-elevator.ru health check: недоступен ({now_text})",
                    "body": body,
                }
                if assignee:
                    issue_payload["assignees"] = [assignee]
                    body += f"\n\n@{assignee}"
                    issue_payload["body"] = body
                issue = _github_request("POST", "/issues", issue_payload)
                state["issue_number"] = issue.get("number")
                state["issue_url"] = issue.get("html_url")

    state["status"] = new_status
    state["consecutive_failures"] = failures
    if previous_status != "down" and new_status == "down":
        state["down_since"] = now_text
    if previous_status == "down" and new_status == "up":
        state.pop("down_since", None)

    heartbeat = _parse_iso(state.get("last_heartbeat"))
    if heartbeat is None or now - heartbeat >= timedelta(days=HEARTBEAT_DAYS):
        state["last_heartbeat"] = now_text

    if state != old_state:
        STATE_PATH.write_text(
            json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(
        "probe:",
        json.dumps(
            {
                "ok": result["ok"],
                "http_status": result["status"],
                "elapsed_ms": result["elapsed_ms"],
                "previous_status": previous_status,
                "status": new_status,
                "consecutive_failures": failures,
                "state_changed": state != old_state,
            },
            ensure_ascii=False,
        ),
    )


if __name__ == "__main__":
    main()
