import asyncio
import queue
import threading
from typing import Optional

import customtkinter as ctk

import database as db
from bot_manager import BotManager

# ── Theme constants ──────────────────────────────────────────
BG       = "#1e1f22"
SURFACE  = "#2b2d31"
SURFACE2 = "#313338"
BORDER   = "#3f4248"
ACCENT   = "#5865f2"
SUCCESS  = "#23a55a"
DANGER   = "#f23f42"
WARN     = "#f0b132"
TEXT     = "#dbdee1"
MUTED    = "#80848e"
CONSOLE  = "#111214"

STATUS_COLORS = {
    "online":        SUCCESS,
    "starting":      WARN,
    "timeout":       WARN,
    "disconnected":  MUTED,
    "stopping":      MUTED,
    "stopped":       MUTED,
    "invalid_token": DANGER,
    "error":         DANGER,
}


class Panel(ctk.CTk):
    def __init__(self, bot_manager: BotManager, loop: asyncio.AbstractEventLoop, log_queue: queue.Queue):
        super().__init__()
        self.bot_manager = bot_manager
        self.loop = loop
        self.log_queue = log_queue

        ctk.set_appearance_mode("dark")
        self.configure(fg_color=BG)
        self.title("Discord DM Tool")
        self.geometry("1100x700")
        self.minsize(900, 600)

        self._build_ui()
        self._poll_logs()
        self._refresh_bots()

    # ── UI Construction ──────────────────────────────────────

    def _build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_sidebar()
        self._build_main()

    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=0, height=46)
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        header.grid_propagate(False)

        ctk.CTkLabel(
            header, text="Discord DM Tool", font=ctk.CTkFont(size=15, weight="bold"),
            text_color=TEXT
        ).pack(side="left", padx=16, pady=0)

        self._ws_label = ctk.CTkLabel(
            header, text="● Ready", font=ctk.CTkFont(size=12),
            text_color=SUCCESS
        )
        self._ws_label.pack(side="right", padx=16)

    def _build_sidebar(self):
        sidebar = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=0, width=260)
        sidebar.grid(row=1, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(5, weight=1)

        # Capsolver API key
        capsolver_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        capsolver_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=(14, 6))
        capsolver_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            capsolver_frame, text="CAPSOLVER API KEY",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self._capsolver_entry = ctk.CTkEntry(
            capsolver_frame, placeholder_text="Paste your Capsolver API key...",
            show="*", fg_color=SURFACE2, border_color=BORDER, text_color=TEXT,
            placeholder_text_color=MUTED, height=34
        )
        self._capsolver_entry.grid(row=1, column=0, sticky="ew", pady=(0, 6))

        ctk.CTkButton(
            capsolver_frame, text="Save Key", command=self._save_capsolver_key,
            fg_color=SURFACE2, hover_color=BORDER, text_color=TEXT,
            font=ctk.CTkFont(size=12, weight="bold"), height=28, corner_radius=6,
            border_color=BORDER, border_width=1
        ).grid(row=2, column=0, sticky="ew")

        # Token input
        token_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        token_frame.grid(row=1, column=0, sticky="ew", padx=12, pady=(4, 6))
        token_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(token_frame, text="ADD USER TOKEN", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=MUTED).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self._token_entry = ctk.CTkEntry(
            token_frame, placeholder_text="Paste user token...",
            show="*", fg_color=SURFACE2, border_color=BORDER, text_color=TEXT,
            placeholder_text_color=MUTED, height=34
        )
        self._token_entry.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self._token_entry.bind("<Return>", lambda e: self._add_bot())

        ctk.CTkButton(
            token_frame, text="+ Add User", command=self._add_bot,
            fg_color=ACCENT, hover_color="#4752c4", text_color="white",
            font=ctk.CTkFont(size=13, weight="bold"), height=34, corner_radius=6
        ).grid(row=2, column=0, sticky="ew")

        # Proxy input
        proxy_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        proxy_frame.grid(row=2, column=0, sticky="ew", padx=12, pady=(4, 6))
        proxy_frame.grid_columnconfigure(0, weight=1)

        proxy_hdr = ctk.CTkFrame(proxy_frame, fg_color="transparent")
        proxy_hdr.grid(row=0, column=0, sticky="ew")
        proxy_hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(proxy_hdr, text="PROXIES", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=MUTED).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self._proxy_count_label = ctk.CTkLabel(
            proxy_hdr, text="0 loaded", font=ctk.CTkFont(size=11),
            text_color=MUTED
        )
        self._proxy_count_label.grid(row=0, column=1, sticky="e")

        self._proxy_box = ctk.CTkTextbox(
            proxy_frame, fg_color=SURFACE2, border_color=BORDER, text_color=TEXT,
            height=72, border_width=1, corner_radius=6,
            font=ctk.CTkFont(family="Consolas", size=11)
        )
        self._proxy_box.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        self._proxy_box.insert("1.0", "# one per line\n# http://user:pass@host:port")

        ctk.CTkButton(
            proxy_frame, text="Apply Proxies", command=self._apply_proxies,
            fg_color=SURFACE2, hover_color=BORDER, text_color=TEXT,
            font=ctk.CTkFont(size=12, weight="bold"), height=28, corner_radius=6,
            border_color=BORDER, border_width=1
        ).grid(row=2, column=0, sticky="ew")

        # Join server section
        join_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        join_frame.grid(row=3, column=0, sticky="ew", padx=12, pady=(4, 6))
        join_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(join_frame, text="JOIN SERVER", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=MUTED).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self._invite_entry = ctk.CTkEntry(
            join_frame, placeholder_text="discord.gg/invite or full URL...",
            fg_color=SURFACE2, border_color=BORDER, text_color=TEXT,
            placeholder_text_color=MUTED, height=34
        )
        self._invite_entry.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self._invite_entry.bind("<Return>", lambda e: self._join_all())

        self._join_btn = ctk.CTkButton(
            join_frame, text="Join All Accounts", command=self._join_all,
            fg_color="#4e5058", hover_color="#5c5f6b", text_color="white",
            font=ctk.CTkFont(size=13, weight="bold"), height=34, corner_radius=6
        )
        self._join_btn.grid(row=2, column=0, sticky="ew")

        # Divider label
        ctk.CTkLabel(sidebar, text="ACTIVE ACCOUNTS", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=MUTED).grid(row=4, column=0, sticky="w", padx=12, pady=(10, 4))

        # Bot list (scrollable)
        self._bot_scroll = ctk.CTkScrollableFrame(
            sidebar, fg_color="transparent", scrollbar_button_color=BORDER,
            scrollbar_button_hover_color=ACCENT
        )
        self._bot_scroll.grid(row=5, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self._bot_scroll.grid_columnconfigure(0, weight=1)

        self._bot_cards: list = []
        self._empty_label = ctk.CTkLabel(
            self._bot_scroll, text="No accounts added yet",
            font=ctk.CTkFont(size=12), text_color=MUTED
        )
        self._empty_label.grid(row=0, column=0, pady=20)

    def _build_main(self):
        main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        main.grid(row=1, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_columnconfigure(1, weight=1)
        main.grid_rowconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=0)

        self._build_config_panel(main)
        self._build_users_panel(main)
        self._build_console(main)

    def _build_config_panel(self, parent):
        frame = ctk.CTkFrame(parent, fg_color=SURFACE2, corner_radius=0)
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 1))
        frame.grid_columnconfigure(0, weight=1)

        # Header
        hdr = ctk.CTkFrame(frame, fg_color=SURFACE, corner_radius=0, height=38)
        hdr.grid(row=0, column=0, sticky="ew")
        hdr.grid_propagate(False)
        ctk.CTkLabel(hdr, text="DM Configuration", font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=TEXT).pack(side="left", padx=14)

        body = ctk.CTkFrame(frame, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=14, pady=14)
        body.grid_columnconfigure(0, weight=1)

        def field(parent, label, row, placeholder, show=None):
            ctk.CTkLabel(parent, text=label, font=ctk.CTkFont(size=11, weight="bold"),
                         text_color=MUTED).grid(row=row*2, column=0, sticky="w", pady=(8, 2))
            entry = ctk.CTkEntry(
                parent, placeholder_text=placeholder,
                fg_color=SURFACE, border_color=BORDER, text_color=TEXT,
                placeholder_text_color=MUTED, height=34, show=show or ""
            )
            entry.grid(row=row*2+1, column=0, sticky="ew")
            return entry

        self._guild_entry    = field(body, "GUILD ID", 0, "e.g. 1234567890123456789")
        self._category_entry = field(body, "VOICE CATEGORY ID", 1, "e.g. 1234567890123456789")

        ctk.CTkLabel(body, text="MESSAGE", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=MUTED).grid(row=4, column=0, sticky="w", pady=(8, 2))
        self._message_text = ctk.CTkTextbox(
            body, fg_color=SURFACE, border_color=BORDER, text_color=TEXT,
            height=120, border_width=2, corner_radius=6
        )
        self._message_text.grid(row=5, column=0, sticky="ew")

        btn_row = ctk.CTkFrame(body, fg_color="transparent")
        btn_row.grid(row=6, column=0, sticky="ew", pady=(12, 0))
        btn_row.grid_columnconfigure(0, weight=1)
        btn_row.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            btn_row, text="Preview Users", command=self._preview_users,
            fg_color=SURFACE, hover_color=BORDER, text_color=TEXT,
            font=ctk.CTkFont(size=13, weight="bold"), height=36, corner_radius=6,
            border_color=BORDER, border_width=1
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4))

        self._send_btn = ctk.CTkButton(
            btn_row, text="Send DMs", command=self._send_dms,
            fg_color=SUCCESS, hover_color="#1a7a44", text_color="white",
            font=ctk.CTkFont(size=13, weight="bold"), height=36, corner_radius=6
        )
        self._send_btn.grid(row=0, column=1, sticky="ew", padx=(4, 0))

    def _build_users_panel(self, parent):
        frame = ctk.CTkFrame(parent, fg_color=SURFACE2, corner_radius=0)
        frame.grid(row=0, column=1, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)

        # Header
        hdr = ctk.CTkFrame(frame, fg_color=SURFACE, corner_radius=0, height=38)
        hdr.grid(row=0, column=0, sticky="ew")
        hdr.grid_propagate(False)
        hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(hdr, text="Users in Voice", font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=TEXT).grid(row=0, column=0, sticky="w", padx=14)

        self._user_count_label = ctk.CTkLabel(
            hdr, text="0", font=ctk.CTkFont(size=11, weight="bold"),
            text_color="white", fg_color=ACCENT, corner_radius=10,
            width=28, height=20
        )
        self._user_count_label.grid(row=0, column=1, sticky="e", padx=14)

        self._user_scroll = ctk.CTkScrollableFrame(
            frame, fg_color="transparent",
            scrollbar_button_color=BORDER, scrollbar_button_hover_color=ACCENT
        )
        self._user_scroll.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        self._user_scroll.grid_columnconfigure(0, weight=1)

        self._user_empty = ctk.CTkLabel(
            self._user_scroll, text='Click "Preview Users" to see\nwho is in voice channels',
            font=ctk.CTkFont(size=12), text_color=MUTED, justify="center"
        )
        self._user_empty.grid(row=0, column=0, pady=30)

        self._user_widgets: list = []

    def _build_console(self, parent):
        frame = ctk.CTkFrame(parent, fg_color=CONSOLE, corner_radius=0, height=200)
        frame.grid(row=1, column=0, columnspan=2, sticky="ew")
        frame.grid_propagate(False)
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)

        hdr = ctk.CTkFrame(frame, fg_color=SURFACE, corner_radius=0, height=30)
        hdr.grid(row=0, column=0, sticky="ew")
        hdr.grid_propagate(False)
        hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(hdr, text="Log Output", font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=MUTED).grid(row=0, column=0, sticky="w", padx=12)

        ctk.CTkButton(
            hdr, text="Clear", command=self._clear_console,
            fg_color="transparent", hover_color=SURFACE2, text_color=MUTED,
            font=ctk.CTkFont(size=11), height=22, width=50, corner_radius=4
        ).grid(row=0, column=1, sticky="e", padx=8)

        self._console = ctk.CTkTextbox(
            frame, fg_color=CONSOLE, text_color="#b9bbbe",
            font=ctk.CTkFont(family="Consolas", size=12),
            state="disabled", wrap="word", border_width=0, corner_radius=0
        )
        self._console.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)

    # ── Bot Management ───────────────────────────────────────

    def _save_capsolver_key(self):
        key = self._capsolver_entry.get().strip()
        self.bot_manager.set_capsolver_key(key)
        self._capsolver_entry.configure(border_color=SUCCESS if key else BORDER)
        self._append_log("[Capsolver] API key saved" if key else "[Capsolver] API key cleared")

    def _apply_proxies(self):
        raw = self._proxy_box.get("1.0", "end")
        proxies = [
            line.strip()
            for line in raw.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        self.bot_manager.set_proxies(proxies)
        count = len(proxies)
        self._proxy_count_label.configure(
            text=f"{count} loaded",
            text_color=SUCCESS if count else MUTED
        )
        self._append_log(f"[Proxy] {count} proxy/proxies applied (round-robin)")

    def _add_bot(self):
        token = self._token_entry.get().strip()
        if not token:
            return
        self._token_entry.delete(0, "end")
        self._append_log(f"[System] Adding user token {token[:20]}...")

        def run():
            future = asyncio.run_coroutine_threadsafe(
                self.bot_manager.add_bot(token), self.loop
            )
            try:
                result = future.result(timeout=35)
                self._append_log(
                    f"[System] User added: {result.get('username', '?')} — {result['status']}"
                )
            except Exception as e:
                self._append_log(f"[Error] Failed to add bot: {e}")
            self.after(0, self._refresh_bots)

        threading.Thread(target=run, daemon=True).start()

    def _remove_bot(self, bot_id: str):
        def run():
            asyncio.run_coroutine_threadsafe(
                self.bot_manager.remove_bot(bot_id), self.loop
            ).result(timeout=10)
            self.after(0, self._refresh_bots)

        threading.Thread(target=run, daemon=True).start()

    def _join_all(self):
        invite = self._invite_entry.get().strip()
        if not invite:
            self._append_log("[Error] Paste an invite link first")
            return

        online = [b for b in self.bot_manager.get_bots_status() if b["status"] == "online"]
        if not online:
            self._append_log("[Error] No online accounts to join with")
            return

        self._join_btn.configure(state="disabled", text="Joining...")
        self._append_log(f"[Join] Starting — {len(online)} account(s) → {invite}")

        def run():
            future = asyncio.run_coroutine_threadsafe(
                self.bot_manager.join_all(invite), self.loop
            )
            try:
                result = future.result(timeout=len(online) * 5 + 10)
                self.after(0, lambda: self._append_log(
                    f"[Join] Complete — joined: {result['joined']}  "
                    f"failed: {result['failed']}  total: {result['total']}"
                ))
            except Exception as e:
                self.after(0, lambda: self._append_log(f"[Error] Join failed: {e}"))
            finally:
                self.after(0, lambda: self._join_btn.configure(
                    state="normal", text="Join All Accounts"
                ))

        threading.Thread(target=run, daemon=True).start()

    def _refresh_bots(self):
        bots = self.bot_manager.get_bots_status()

        # Clear old cards
        for w in self._bot_cards:
            w.destroy()
        self._bot_cards.clear()

        if not bots:
            self._empty_label.grid(row=0, column=0, pady=20)
        else:
            self._empty_label.grid_remove()
            for i, bot in enumerate(bots):
                card = self._make_bot_card(bot)
                card.grid(row=i, column=0, sticky="ew", padx=4, pady=3)
                self._bot_cards.append(card)

        self.after(5000, self._refresh_bots)

    def _make_bot_card(self, bot: dict) -> ctk.CTkFrame:
        card = ctk.CTkFrame(
            self._bot_scroll, fg_color=SURFACE2,
            corner_radius=6, border_color=BORDER, border_width=1
        )
        card.grid_columnconfigure(1, weight=1)

        color = STATUS_COLORS.get(bot["status"], MUTED)

        dot = ctk.CTkLabel(card, text="●", font=ctk.CTkFont(size=14),
                           text_color=color, width=18)
        dot.grid(row=0, column=0, rowspan=3, padx=(8, 4), pady=6)

        ctk.CTkLabel(
            card, text=bot["username"], font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT, anchor="w"
        ).grid(row=0, column=1, sticky="w")

        ctk.CTkLabel(
            card, text=bot["status"], font=ctk.CTkFont(size=11),
            text_color=color, anchor="w"
        ).grid(row=1, column=1, sticky="w")

        proxy = bot.get("proxy")
        proxy_text = proxy if proxy else "no proxy"
        ctk.CTkLabel(
            card, text=proxy_text, font=ctk.CTkFont(family="Consolas", size=10),
            text_color=ACCENT if proxy else MUTED, anchor="w"
        ).grid(row=2, column=1, sticky="w", pady=(0, 4))

        ctk.CTkButton(
            card, text="✕", width=24, height=24, corner_radius=4,
            fg_color="transparent", hover_color=SURFACE,
            text_color=MUTED, font=ctk.CTkFont(size=13),
            command=lambda bid=bot["bot_id"]: self._remove_bot(bid)
        ).grid(row=0, column=2, rowspan=3, padx=6)

        return card

    # ── Voice Users ──────────────────────────────────────────

    def _preview_users(self):
        guild_id  = self._guild_entry.get().strip()
        category  = self._category_entry.get().strip()

        if not guild_id or not category:
            self._append_log("[Error] Enter both Guild ID and Category Name first")
            return

        try:
            users = self.bot_manager.get_voice_users(category, guild_id)
            self._render_users(users, show_status=False)
            self._append_log(f"[System] Found {len(users)} user(s) in voice under '{category}'")
        except Exception as e:
            self._append_log(f"[Error] Preview failed: {e}")

    def _render_users(self, users: list, show_status: bool = False):
        for w in self._user_widgets:
            w.destroy()
        self._user_widgets.clear()

        count = len(users)
        self._user_count_label.configure(text=str(count))

        if not users:
            lbl = ctk.CTkLabel(
                self._user_scroll, text="No users found in voice channels\nfor that category",
                font=ctk.CTkFont(size=12), text_color=MUTED, justify="center"
            )
            lbl.grid(row=0, column=0, pady=30)
            self._user_widgets.append(lbl)
            return

        self._user_empty.grid_remove()

        for i, user in enumerate(users):
            row_frame = ctk.CTkFrame(
                self._user_scroll, fg_color=SURFACE if i % 2 == 0 else SURFACE2,
                corner_radius=4, height=34
            )
            row_frame.grid(row=i, column=0, sticky="ew", padx=2, pady=1)
            row_frame.grid_columnconfigure(0, weight=1)
            row_frame.grid_propagate(False)

            name_text = f"{user['display_name']}  —  #{user.get('channel', '')}"
            ctk.CTkLabel(
                row_frame, text=name_text, font=ctk.CTkFont(size=12),
                text_color=TEXT, anchor="w"
            ).grid(row=0, column=0, sticky="w", padx=8)

            if show_status:
                status = user.get("status", "")
                s_color = SUCCESS if status == "sent" else DANGER
                ctk.CTkLabel(
                    row_frame, text=status, font=ctk.CTkFont(size=11, weight="bold"),
                    text_color=s_color
                ).grid(row=0, column=1, sticky="e", padx=8)

            self._user_widgets.append(row_frame)

    # ── DM Send ──────────────────────────────────────────────

    def _send_dms(self):
        guild_id = self._guild_entry.get().strip()
        category = self._category_entry.get().strip()
        message  = self._message_text.get("1.0", "end").strip()

        if not guild_id:
            self._append_log("[Error] Guild ID is required")
            return
        if not category:
            self._append_log("[Error] Category name is required")
            return
        if not message:
            self._append_log("[Error] Message cannot be empty")
            return

        online_bots = [b for b in self.bot_manager.get_bots_status() if b["status"] == "online"]
        if not online_bots:
            self._append_log("[Error] No online accounts available")
            return

        confirmed = ctk.CTkInputDialog(
            text=f'Type "send" to confirm DMing users in "{category}"',
            title="Confirm DM Campaign"
        ).get_input()

        if confirmed != "send":
            self._append_log("[System] DM campaign cancelled")
            return

        self._send_btn.configure(state="disabled", text="Sending...")
        self._append_log(f"[System] Starting campaign — category: '{category}', guild: {guild_id}")

        def run():
            future = asyncio.run_coroutine_threadsafe(
                self.bot_manager.send_dms(category, message, guild_id, db),
                self.loop
            )
            try:
                result = future.result(timeout=600)
                # Attach status to user list for rendering
                result_map = {r["username"]: r["status"] for r in result["results"]}
                users_with_status = [
                    {**u, "status": result_map.get(u["username"], "?")}
                    for u in self.bot_manager.get_voice_users(category, guild_id)
                    # fallback: re-render from results directly
                ] if False else result["results"]

                self.after(0, lambda: self._render_users(
                    [{"display_name": r["display_name"], "channel": "", "username": r["username"],
                      "status": r["status"]} for r in result["results"]],
                    show_status=True
                ))
            except Exception as e:
                self.after(0, lambda: self._append_log(f"[Error] Campaign error: {e}"))
            finally:
                self.after(0, lambda: self._send_btn.configure(state="normal", text="Send DMs"))

        threading.Thread(target=run, daemon=True).start()

    # ── Console ──────────────────────────────────────────────

    def _append_log(self, msg: str):
        self._console.configure(state="normal")
        self._console.insert("end", msg + "\n")
        self._console.see("end")
        # Keep last 500 lines
        lines = int(self._console.index("end-1c").split(".")[0])
        if lines > 500:
            self._console.delete("1.0", f"{lines - 500}.0")
        self._console.configure(state="disabled")
        db.log(msg)

    def _clear_console(self):
        self._console.configure(state="normal")
        self._console.delete("1.0", "end")
        self._console.configure(state="disabled")

    def _poll_logs(self):
        try:
            while True:
                msg = self.log_queue.get_nowait()
                self._append_log(msg)
        except queue.Empty:
            pass
        self.after(150, self._poll_logs)
