import asyncio
import random
import uuid
import queue
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

import aiohttp
import discord

CAPSOLVER_URL = "https://api.capsolver.com"
DISCORD_URL   = "https://discord.com"


async def _solve_hcaptcha(api_key: str, sitekey: str, rqdata: Optional[str] = None) -> str:
    """Solve an hCaptcha challenge via the Capsolver API and return the response token."""
    task: dict = {
        "type": "HCaptchaTaskProxyless",
        "websiteURL": DISCORD_URL,
        "websiteKey": sitekey,
    }
    if rqdata:
        task["enterprisePayload"] = {"rqdata": rqdata}

    payload = {"clientKey": api_key, "task": task}

    async with aiohttp.ClientSession() as session:
        async with session.post(f"{CAPSOLVER_URL}/createTask", json=payload) as resp:
            data = await resp.json()

        if data.get("errorId"):
            raise RuntimeError(
                f"Capsolver createTask error: {data.get('errorDescription', 'unknown')}"
            )

        task_id = data["taskId"]

        for _ in range(30):
            await asyncio.sleep(3)
            poll = {"clientKey": api_key, "taskId": task_id}
            async with session.post(f"{CAPSOLVER_URL}/getTaskResult", json=poll) as resp:
                result = await resp.json()

            if result.get("errorId"):
                raise RuntimeError(
                    f"Capsolver getTaskResult error: {result.get('errorDescription', 'unknown')}"
                )

            if result.get("status") == "ready":
                return result["solution"]["gRecaptchaResponse"]

    raise TimeoutError("Capsolver: captcha solve timed out after 90 seconds")


class BotInstance:
    def __init__(
        self,
        token: str,
        bot_id: str,
        log_queue: queue.Queue,
        proxy: Optional[str] = None,
        get_capsolver_key: Optional[Callable[[], Optional[str]]] = None,
    ):
        self.token = token
        self.bot_id = bot_id
        self._log_queue = log_queue
        self.proxy = proxy
        self._get_capsolver_key = get_capsolver_key or (lambda: None)
        self.client: Optional[discord.Client] = None
        self._task: Optional[asyncio.Task] = None
        self.status = "starting"
        self.username: Optional[str] = None
        self.user_id: Optional[int] = None

    def _log(self, msg: str):
        self._log_queue.put(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

    async def start(self):
        kwargs = {}
        if self.proxy:
            kwargs["proxy"] = self.proxy

        async def captcha_handler(exception) -> str:
            api_key = self._get_capsolver_key()
            if not api_key:
                self._log("[Captcha] hCaptcha required but no Capsolver API key is set")
                raise exception
            sitekey = getattr(exception, "sitekey", None)
            rqdata  = getattr(exception, "rqdata", None)
            self._log(f"[Captcha] Solving hCaptcha for {self.username or 'account'}...")
            token = await _solve_hcaptcha(api_key, sitekey, rqdata)
            self._log("[Captcha] hCaptcha solved successfully")
            return token

        kwargs["captcha_handler"] = captcha_handler
        self.client = discord.Client(**kwargs)

        @self.client.event
        async def on_ready():
            self.status = "online"
            self.username = str(self.client.user)
            self.user_id = self.client.user.id
            proxy_info = f" via {self.proxy}" if self.proxy else ""
            self._log(f"[User] {self.username} is online{proxy_info}")

        @self.client.event
        async def on_disconnect():
            if self.status == "online":
                self.status = "disconnected"
                self._log(f"[User] {self.username} disconnected")

        self._task = asyncio.create_task(self._run())

        # Wait up to 30s for the bot to come online
        for _ in range(300):
            if self.status == "online":
                return
            await asyncio.sleep(0.1)

        if self.status != "online":
            self.status = "timeout"
            self._log(f"[Bot] Token timed out (not online after 30s): {self.token[:20]}...")

    async def _run(self):
        try:
            await self.client.start(self.token)
        except discord.LoginFailure:
            self.status = "invalid_token"
            self._log(f"[User] Invalid token: {self.token[:20]}...")
        except Exception as e:
            self.status = "error"
            self._log(f"[User] Error: {e}")

    async def stop(self):
        self.status = "stopping"
        if self.client:
            try:
                await self.client.close()
            except Exception:
                pass
        if self._task:
            self._task.cancel()
        self.status = "stopped"

    def is_in_guild(self, guild_id: str) -> bool:
        if not self.client:
            return False
        return any(str(g.id) == guild_id for g in self.client.guilds)

    def get_voice_members_in_category(
        self, category_id: str, guild_id: str
    ) -> List[discord.Member]:
        if not self.client or self.status != "online":
            return []

        guild = discord.utils.get(self.client.guilds, id=int(guild_id))
        if not guild:
            return []

        members: List[discord.Member] = []
        for category in guild.categories:
            if str(category.id) == category_id:
                for channel in category.voice_channels:
                    for member in channel.members:
                        if not member.bot:
                            members.append(member)
        return members

    async def join_server(self, invite_code: str) -> bool:
        try:
            await self.client.accept_invite(invite_code)
            self._log(f"[Join] {self.username} joined via {invite_code}")
            return True
        except discord.NotFound:
            self._log(f"[Join] {self.username} — invite not found or expired")
            return False
        except discord.HTTPException as e:
            self._log(f"[Join] {self.username} — failed ({e.status}: {e.text})")
            return False
        except Exception as e:
            self._log(f"[Join] {self.username} — error: {e}")
            return False

    async def send_dm(self, member: discord.Member, message: str) -> bool:
        try:
            await member.send(message)
            return True
        except discord.Forbidden:
            self._log(f"[DM] Cannot DM {member.display_name} — DMs are closed")
            return False
        except discord.HTTPException as e:
            self._log(f"[DM] HTTP error DMing {member.display_name}: {e}")
            return False


class BotManager:
    def __init__(self, log_queue: queue.Queue):
        self._log_queue = log_queue
        self.bots: Dict[str, BotInstance] = {}
        self.proxies: List[str] = []
        self._proxy_index: int = 0
        self.capsolver_key: Optional[str] = None

    def _log(self, msg: str):
        self._log_queue.put(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

    def set_capsolver_key(self, key: str):
        self.capsolver_key = key.strip() or None

    def set_proxies(self, proxies: List[str]):
        self.proxies = [p.strip() for p in proxies if p.strip()]
        self._proxy_index = 0
        self._log(f"[Proxy] Loaded {len(self.proxies)} proxy/proxies")

    def _next_proxy(self) -> Optional[str]:
        if not self.proxies:
            return None
        proxy = self.proxies[self._proxy_index % len(self.proxies)]
        self._proxy_index += 1
        return proxy

    async def add_bot(self, token: str) -> dict:
        bot_id = str(uuid.uuid4())
        proxy = self._next_proxy()
        bot = BotInstance(
            token, bot_id, self._log_queue,
            proxy=proxy,
            get_capsolver_key=lambda: self.capsolver_key,
        )
        self.bots[bot_id] = bot
        await bot.start()
        return {
            "bot_id": bot_id,
            "username": bot.username,
            "user_id": str(bot.user_id) if bot.user_id else None,
            "status": bot.status,
            "proxy": proxy,
        }

    async def remove_bot(self, bot_id: str):
        bot = self.bots.pop(bot_id, None)
        if bot:
            await bot.stop()
            self._log(f"[System] Removed user {bot.username or bot_id[:8]}")

    def get_bots_status(self) -> list:
        return [
            {
                "bot_id": b.bot_id,
                "username": b.username or "Connecting...",
                "status": b.status,
                "proxy": b.proxy,
            }
            for b in self.bots.values()
        ]

    @staticmethod
    def _parse_invite_code(invite_url: str) -> str:
        """Extract invite code from any discord.gg/invite URL or bare code."""
        url = invite_url.strip().rstrip("/")
        for prefix in ("https://discord.gg/", "http://discord.gg/", "discord.gg/",
                       "https://discord.com/invite/", "http://discord.com/invite/",
                       "discord.com/invite/"):
            if url.startswith(prefix):
                return url[len(prefix):]
        return url  # assume it's already a bare code

    async def join_all(self, invite_url: str) -> dict:
        code = self._parse_invite_code(invite_url)
        if not code:
            self._log("[Join] No invite code provided")
            return {"joined": 0, "failed": 0, "total": 0}

        online = [b for b in self.bots.values() if b.status == "online"]
        if not online:
            self._log("[Join] No online accounts to join with")
            return {"joined": 0, "failed": 0, "total": 0}

        self._log(f"[Join] Joining with {len(online)} account(s) — invite: {code}")
        joined, failed = 0, 0

        for bot in online:
            ok = await bot.join_server(code)
            if ok:
                joined += 1
            else:
                failed += 1
            await asyncio.sleep(1.5)  # stagger joins to avoid triggering detection

        self._log(f"[Join] Done — joined: {joined}  failed: {failed}  total: {len(online)}")
        return {"joined": joined, "failed": failed, "total": len(online)}

    def get_voice_users(self, category_id: str, guild_id: str) -> List[dict]:
        seen: set = set()
        users: List[dict] = []

        for bot in self.bots.values():
            if bot.status != "online" or not bot.is_in_guild(guild_id):
                continue
            for member in bot.get_voice_members_in_category(category_id, guild_id):
                if member.id not in seen:
                    seen.add(member.id)
                    users.append({
                        "id": str(member.id),
                        "display_name": member.display_name,
                        "username": str(member),
                        "channel": member.voice.channel.name if member.voice else "?",
                    })

        return users

    async def send_dms(
        self, category_id: str, message: str, guild_id: str, db=None
    ) -> dict:
        # Only use bots that are actually in the target server
        eligible: List[BotInstance] = [
            b for b in self.bots.values()
            if b.status == "online" and b.is_in_guild(guild_id)
        ]

        skipped_bots = len(self.bots) - len(eligible)
        if skipped_bots:
            self._log(f"[System] Skipping {skipped_bots} bot(s) not in this server")

        if not eligible:
            self._log("[System] No eligible bots in the target server — aborting")
            return {"sent": 0, "failed": 0, "total": 0, "results": []}

        # Collect unique members across all eligible bots
        seen: set = set()
        assignments: List[Tuple[discord.Member, BotInstance]] = []

        for bot in eligible:
            for member in bot.get_voice_members_in_category(category_id, guild_id):
                if member.id not in seen:
                    seen.add(member.id)
                    assignments.append((member, bot))

        total = len(assignments)
        self._log(f"[System] Found {total} unique user(s) in voice — starting DM campaign")

        sent, failed = 0, 0
        results: List[dict] = []

        for member, bot in assignments:
            self._log(f"[DM] → {member.display_name} ({member.guild.name})")
            ok = await bot.send_dm(member, message)
            status = "sent" if ok else "failed"

            if ok:
                sent += 1
                self._log(f"[DM] ✓ Sent to {member.display_name}")
            else:
                failed += 1

            results.append({
                "display_name": member.display_name,
                "username": str(member),
                "user_id": str(member.id),
                "status": status,
            })

            if db:
                db.log_dm(str(member.id), str(member), message, status)

            await asyncio.sleep(random.uniform(1.0, 3.0))

        self._log(
            f"[System] Campaign complete — sent: {sent}  failed: {failed}  total: {total}"
        )
        return {"sent": sent, "failed": failed, "total": total, "results": results}
