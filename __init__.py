from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from gateway.platforms import _shared
from gateway.platforms.base import (
    BasePlatformAdapter,
    MessageEvent,
    MessageType,
    Platform,
    SendResult,
    SessionSource,
)

logger = logging.getLogger(__name__)

DEFAULT_BALE_HOST = "tapi.bale.ai"

_ENV_SPEC = (
    ("BALE_BOT_TOKEN", "token", str),
    ("BALE_API_HOST", "api_host", str),
)

_YAML_SPEC = (
    ("token", "BALE_BOT_TOKEN", "secret"),
    ("api_host", "BALE_API_HOST", "str"),
)

def _resolve_token(extra: Optional[Dict[str, Any]] = None) -> str:
    if extra and extra.get("token"):
        return str(extra["token"]).strip()
    tok = _shared.get_scoped_secret("BALE_BOT_TOKEN") or os.environ.get("BALE_BOT_TOKEN", "")
    if tok and tok.strip():
        return tok.strip()
    env_path = Path("/opt/data/.env")
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("BALE_BOT_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""

class BaleAdapter(BasePlatformAdapter):
    def __init__(self, config: Any) -> None:
        super().__init__(config, Platform("bale"))
        extra = getattr(config, "extra", {}) or {}
        self.token: str = _resolve_token(extra)
        host = (
            extra.get("api_host")
            or _shared.get_scoped_secret("BALE_API_HOST")
            or os.environ.get("BALE_API_HOST", DEFAULT_BALE_HOST)
        ).strip()
        host = host.replace("https://", "").replace("http://", "").strip("/")
        if not host or host == "bale.ai":
            host = DEFAULT_BALE_HOST
        self.api_url = f"https://{host}/bot{self.token}"
        self._client: Optional[httpx.AsyncClient] = None
        self._poll_task: Optional[asyncio.Task] = None
        self._offset: int = 0
        self._running: bool = False

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        if not self.token:
            logger.error("BALE_BOT_TOKEN is not set.")
            return False
        self._client = httpx.AsyncClient(timeout=40.0)
        try:
            resp = await self._client.get(f"{self.api_url}/getMe")
            data = resp.json()
            if not data.get("ok"):
                logger.error("Bale getMe failed: %s", data)
                return False
            bot_user = data.get("result", {}).get("username", "bale_bot")
            logger.info("Connected to Bale as @%s", bot_user)
        except Exception as exc:
            logger.error("Failed to reach Bale API: %s", exc)
            return False
        self._running = True
        self._poll_task = asyncio.create_task(self._poll_loop())
        return True

    async def disconnect(self) -> None:
        self._running = False
        if self._poll_task:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
            self._poll_task = None
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _poll_loop(self) -> None:
        assert self._client is not None
        while self._running:
            try:
                resp = await self._client.get(
                    f"{self.api_url}/getUpdates",
                    params={"offset": self._offset, "timeout": 25},
                )
                payload = resp.json()
                if not payload.get("ok"):
                    await asyncio.sleep(3)
                    continue
                for update in payload.get("result", []):
                    self._offset = max(self._offset, update["update_id"] + 1)
                    await self._handle_update(update)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("Bale polling error: %s", exc)
                await asyncio.sleep(3)

    async def _handle_update(self, update: Dict[str, Any]) -> None:
        msg = update.get("message")
        if not msg:
            return
        text = msg.get("text")
        if not text:
            return
        sender = msg.get("from", {})
        chat = msg.get("chat", {})
        user_id = str(sender.get("id", ""))
        chat_id = str(chat.get("id", ""))
        chat_type = "group" if chat.get("type") in ("group", "supergroup") else "dm"
        source = SessionSource(
            platform=Platform("bale"),
            chat_id=chat_id,
            chat_name=chat.get("title") or sender.get("first_name") or chat_id,
            chat_type=chat_type,
            user_id=user_id,
            user_name=sender.get("username") or sender.get("first_name") or user_id,
        )
        event = MessageEvent(
            text=text,
            message_type=MessageType.TEXT,
            source=source,
            message_id=str(msg.get("message_id", "")),
            raw_message=msg,
        )
        await self.handle_message(event)

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        if not self._client:
            return SendResult(success=False, error="Bale client not connected")
        chunks = [content[i : i + 4000] for i in range(0, len(content), 4000)] or [""]
        last_msg_id: Optional[str] = None
        for idx, chunk in enumerate(chunks):
            body: Dict[str, Any] = {
                "chat_id": int(chat_id) if chat_id.lstrip("-").isdigit() else chat_id,
                "text": chunk,
            }
            if reply_to and idx == 0 and reply_to.isdigit():
                body["reply_to_message_id"] = int(reply_to)
            try:
                resp = await self._client.post(f"{self.api_url}/sendMessage", json=body)
                data = resp.json()
                if not data.get("ok"):
                    return SendResult(success=False, error=str(data))
                last_msg_id = str(data.get("result", {}).get("message_id", ""))
            except Exception as exc:
                return SendResult(success=False, error=str(exc))
        return SendResult(success=True, message_id=last_msg_id)

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        if self._client:
            try:
                # cid = int(chat_id) if str(chat_id).lstrip("").isdigit() else chat_id
                cid = int(chat_id) if str(chat_id).lstrip("-").isdigit() else chat_id
                resp = await self._client.get(f"{self.api_url}/getChat", params={"chat_id": cid})
                data = resp.json()
                if data.get("ok") and isinstance(data.get("result"), dict):
                    res = data["result"]
                    return {
                        "name": res.get("title") or res.get("first_name") or str(chat_id),
                        "type": "group" if res.get("type") in ("group", "supergroup") else "dm",
                    }
            except Exception:
                pass
        return {"name": str(chat_id), "type": "dm"}

def check_bale_ready() -> bool:
    return bool(_resolve_token())

def _is_connected(config: Any) -> bool:
    extra = getattr(config, "extra", {}) or {}
    return bool(_resolve_token(extra))

def _env_enablement() -> Optional[Dict[str, Any]]:
    return _shared.seed_extra_from_env(_ENV_SPEC)

def _apply_yaml_config(yaml_cfg: Dict[str, Any], platform_cfg: Any) -> Optional[Dict[str, Any]]:
    return _shared.apply_yaml_bridge(platform_cfg, _YAML_SPEC)

def register(ctx: Any) -> None:
    ctx.register_platform(
        name="bale",
        label="Bale Messenger",
        adapter_factory=lambda cfg: BaleAdapter(cfg),
        check_fn=check_bale_ready,
        is_connected=_is_connected,
        required_env=["BALE_BOT_TOKEN"],
        env_enablement_fn=_env_enablement,
        apply_yaml_config_fn=_apply_yaml_config,
        allowed_users_env="BALE_ALLOWED_USERS",
        max_message_length=4096,
    )
