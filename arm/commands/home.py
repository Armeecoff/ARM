"""Умный дом через Home Assistant REST API."""
from __future__ import annotations

import re

from arm import context
from arm.http import post_json
from arm.registry import ArgSpec, CommandRegistry


def _ha():
    a = context.get_assistant()
    ha = a.cfg.get("home_assistant", {})
    url = (ha.get("url") or "").rstrip("/")
    token = ha.get("token") or ""
    if not url or not token:
        return None, None, ("Home Assistant не настроен: укажите home_assistant.url "
                            "и home_assistant.token в config.json.")
    return url, token, None


def _call_service(url: str, token: str, domain: str, service: str,
                  data: dict | None = None) -> dict:
    return post_json(
        f"{url}/api/services/{domain}/{service}",
        payload=data or {},
        headers={"Authorization": f"Bearer {token}"},
        timeout=15,
    )


def register(registry: CommandRegistry) -> None:

    @registry.command(
        "свет",
        aliases=("включи свет", "выключи свет", "lamp", "лампа"),
        description="Включить/выключить свет и яркость в Home Assistant",
        args=(ArgSpec("brightness", "integer", "Яркость 0-100", default=None),),
        examples=["включи свет", "выключи свет", "свет 50"],
        always_local=True,
    )
    def light_cmd(brightness: int = None, text: str = "") -> str:
        url, token, err = _ha()
        if err:
            return err
        ha = context.get_assistant().cfg.get("home_assistant", {})
        entity = ha.get("light_entity") or "light.living_room"
        t = (text or "").lower()
        if re.search(r"выкл|откл|погаси|выруби", t):
            _call_service(url, token, "light", "turn_off", {"entity_id": entity})
            return "Свет выключен."
        if brightness is None and re.search(r"\d", t):
            m = re.search(r"(\d+)", t)
            brightness = int(m.group(1)) if m else None
        data = {"entity_id": entity}
        if brightness is not None:
            data["brightness_pct"] = max(0, min(100, int(brightness)))
        _call_service(url, token, "light", "turn_on", data)
        if brightness is not None:
            return f"Свет включён, яркость {brightness}%."
        return "Свет включён."

    @registry.command(
        "выполни команду для умного дома",
        aliases=("home assistant", "команда ha", "сервис ha"),
        description="Вызвать любой сервис Home Assistant",
        args=(
            ArgSpec("domain", "string", "Домен, например light, switch, climate"),
            ArgSpec("service", "string", "Сервис, например turn_on, turn_off"),
            ArgSpec("entity_id", "string", "ID сущности, например switch.coffee",
                    default=None),
        ),
        examples=["выполни команду для умного дома switch turn_on switch.coffee"],
    )
    def ha_service_cmd(domain: str = "", service: str = "",
                       entity_id: str = None) -> str:
        url, token, err = _ha()
        if err:
            return err
        data = {}
        if entity_id:
            data["entity_id"] = entity_id
        _call_service(url, token, domain.strip(), service.strip(), data)
        return f"Сервис {domain}.{service} выполнен."
