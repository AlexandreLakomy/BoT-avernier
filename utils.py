# utils.py
# Fonctions et constantes partagées entre les différentes commandes.

import json
import math
import os
from datetime import datetime

import discord

LEDGER_FILE = "ledger.json"
PENDING_FILE = "pending.json"
HISTORY_FILE = "history.json"
CREDITS_FILE = "credits.json"

MAX_FIELDS_PER_PAGE = 24  # Discord limite à 25 fields par embed, on garde une marge
PAGE_CHAR_LIMIT = 5500    # Discord limite à 6000 caractères par embed, on garde une marge

ICONS = {
    "Tournée": "🍻",
    "Viennoiserie": "🥐",
    "Kebab": "🌯",
    "Café": "☕",
}


# ============================================================
# 🔵 FICHIERS JSON
# ============================================================
def _load_json(path):
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)


def load_ledger():
    return _load_json(LEDGER_FILE)


def save_ledger(data):
    _save_json(LEDGER_FILE, data)


def load_pending():
    return _load_json(PENDING_FILE)


def save_pending(data):
    _save_json(PENDING_FILE, data)


def load_history():
    return _load_json(HISTORY_FILE)


def save_history(data):
    _save_json(HISTORY_FILE, data)


def load_credits():
    return _load_json(CREDITS_FILE)


def save_credits(data):
    _save_json(CREDITS_FILE, data)


def item_totals_text(counter):
    """Counter {item: quantité} -> "🍻 Tournée ×2 • ☕ Café ×1"."""
    return " • ".join(
        f"{ICONS.get(item, '❓')} {item} ×{qty}" for item, qty in sorted(counter.items()) if qty > 0
    )


# ============================================================
# 🔵 FORMATAGE
# ============================================================
def format_duration(seconds):
    """Formate une durée en "Xh Ymin" (arrondie à la minute supérieure)."""
    total_minutes = max(0, math.ceil(seconds / 60))
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours}h\u00A0{minutes}min" if hours > 0 else f"{minutes}min"


def format_date(iso):
    """Formate une date ISO en "25/12/2026 à 08:41" (ou "date inconnue")."""
    if not iso:
        return "date inconnue"
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y à %H:%M")


def mention_list(user_ids, limit=5):
    """Mentions (affichées avec le pseudo, sans notification), limitées à `limit` puis "+N"."""
    if not user_ids:
        return "Personne"
    shown = ", ".join(f"<@{uid}>" for uid in user_ids[:limit])
    extra = len(user_ids) - limit
    return shown + (f" +{extra}" if extra > 0 else "")


# ============================================================
# 🔵 PAGINATION
# ============================================================
class EmbedPaginator:
    """Construit une liste d'embeds en respectant les limites de Discord."""

    def __init__(self, title, description, color, max_fields=MAX_FIELDS_PER_PAGE):
        self.title = title
        self.description = description
        self.color = color
        self.max_fields = min(max_fields, MAX_FIELDS_PER_PAGE)
        self.pages = []
        self._start_page()

    def _start_page(self):
        self.current = discord.Embed(title=self.title, description=self.description, color=self.color)
        self.size = len(self.title or "") + len(self.description or "")
        self.pages.append(self.current)

    def has_room(self, fields, chars):
        """Indique si la page courante peut accueillir `fields` fields totalisant `chars` caractères."""
        return (
            len(self.current.fields) + fields <= self.max_fields
            and self.size + chars <= PAGE_CHAR_LIMIT
        )

    def new_page(self):
        """Commence une nouvelle page (sauf si la page courante est encore vide)."""
        if self.current.fields:
            self._start_page()

    def add_field(self, name, value, inline=True):
        if not self.has_room(1, len(name) + len(value)):
            self.new_page()
        self.current.add_field(name=name, value=value, inline=inline)
        self.size += len(name) + len(value)


class PaginationView(discord.ui.View):
    """Boutons précédent / suivant / fermer, utilisables uniquement par l'auteur de la commande."""

    def __init__(self, pages, user, timeout=90):
        super().__init__(timeout=timeout)
        self.pages = pages
        self.page = 0
        self.user = user
        self.closed = False
        self.update_buttons()

    def set_pages(self, pages):
        """Remplace les pages (actualisation), en restant si possible sur la page courante."""
        self.pages = pages
        self.page = min(self.page, len(pages) - 1)
        self.update_buttons()

    def update_buttons(self):
        self.previous.disabled = self.page == 0
        self.next.disabled = self.page >= len(self.pages) - 1

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("❌ Tu ne peux pas utiliser ces boutons.", ephemeral=True)
            return False
        return True

    async def show_page(self, interaction):
        self.update_buttons()
        await interaction.response.edit_message(embed=self.pages[self.page], view=self)

    @discord.ui.button(label="◀️", style=discord.ButtonStyle.primary)
    async def previous(self, interaction, button):
        self.page = max(0, self.page - 1)
        await self.show_page(interaction)

    @discord.ui.button(label="▶️", style=discord.ButtonStyle.primary)
    async def next(self, interaction, button):
        self.page = min(len(self.pages) - 1, self.page + 1)
        await self.show_page(interaction)

    @discord.ui.button(label="🗑️ Fermer", style=discord.ButtonStyle.danger)
    async def close(self, interaction, button):
        self.closed = True
        self.stop()
        await interaction.response.edit_message(content="Dashboard fermé.", embed=None, view=None)


def apply_footers(pages, footer):
    """Ajoute le footer à chaque page, précédé du numéro de page s'il y en a plusieurs."""
    total = len(pages)
    for i, page in enumerate(pages):
        page.set_footer(text=f"Page {i + 1}/{total} • {footer}" if total > 1 else footer)


async def send_paginated(interaction, pages, footer, view_timeout=90):
    """Envoie les pages en followup, avec des boutons de navigation s'il y en a plusieurs.

    Retourne (message, view) pour permettre une actualisation ultérieure."""
    apply_footers(pages, footer)
    view = PaginationView(pages, interaction.user, timeout=view_timeout)

    if len(pages) > 1:
        message = await interaction.followup.send(embed=pages[0], view=view, wait=True)
    else:
        message = await interaction.followup.send(embed=pages[0], wait=True)
    return message, view
