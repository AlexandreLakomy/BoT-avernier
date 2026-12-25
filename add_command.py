# add_command.py

import asyncio
import logging
import random
from collections import Counter
from datetime import datetime, timedelta

import discord
from discord import app_commands
from discord.ext import commands

from activity import active_since, touch
from credits import KIND_APPEAL, MAX_CREDITS, balance, deliver, log_event, use_credits_on_debts
from history import STATUS_CANCELLED, STATUS_REJECTED, STATUS_VALIDATED, record_proposal
from messages import pick
from utils import (
    ICONS,
    EmbedPaginator,
    apply_footers,
    format_duration,
    item_totals_text,
    load_ledger,
    load_pending,
    save_ledger,
    save_pending,
    send_paginated,
)

log = logging.getLogger(__name__)

# ------------------------------------------------------------
# Règles de vote (le mode de chaque proposition est tiré au sort parmi VOTE_MODES)
#   - "threshold" : validée dès REQUIRED_VOTES réactions avec l'emoji de l'item
#   - "ratio"     : 👍 / 👎 ouvert à tous, décision à l'expiration (égalité : le bot tranche)
#   - "jury"      : JURY_SIZE membres actifs tirés au sort, seuls à pouvoir voter 👍 / 👎.
#                   Verdict dès que tous ont voté ; sinon annulée à l'expiration.
# Droit d'appel : la personne visée peut contester pendant le vote. Les rôles s'inversent et un
# vote 👍 / 👎 ouvert à tous décide : le perdant doit APPEAL_MULTIPLIER fois la quantité, et
# l'appelant gagne APPEAL_CREDIT crédit(s) s'il l'emporte.
# ------------------------------------------------------------
REQUIRED_VOTES = 1        # Votes nécessaires en mode "threshold" (4 en production)
VOTE_MODES = ("threshold", "ratio", "jury")
JURY_SIZE = 3             # Nombre de jurés
JURY_ACTIVITY_DAYS = 3    # Un juré doit avoir écrit un message dans ce nombre de jours
APPEAL_MULTIPLIER = 2     # Le perdant d'un appel doit la quantité multipliée par ce nombre
APPEAL_CREDIT = 1         # Crédits gagnés par l'appelant s'il gagne
MAX_ADD_AMOUNT = 5        # Quantité maximale par proposition
PROPOSAL_TIMEOUT = 60  # ⚠️ TEST : 1 min — remettre 36000 (10h) après les tests
TIMER_REFRESH = 60        # Fréquence de mise à jour du temps restant, en secondes
VOTE_UP = "👍"
VOTE_DOWN = "👎"
LEGACY_VOTE_EMOJI = "👍"  # Emoji des propositions créées avant l'arrivée des votes par item
VOTE_FIELD_NAME = "━━━━━━━━━━━━━"
# Nom exact du rôle Discord à mentionner à chaque nouvelle proposition (None = pas de mention)
PROPOSAL_PING_ROLE = "Taverne"
# Durée de l'actualisation automatique de /dashboardpending, en secondes.
# Discord n'autorise la modification d'une réponse de commande que pendant 15 minutes.
LIVE_DASHBOARD_DURATION = 15 * 60

MODE_THRESHOLD = "threshold"
MODE_RATIO = "ratio"
MODE_JURY = "jury"
MODE_APPEAL = "appeal"
# Les phrases du bot (une tirée au hasard par action) sont dans messages.py


# ============================================================
# 🔵 HELPERS
# ============================================================
def seconds_left(entry):
    return (datetime.fromisoformat(entry["expires_at"]) - datetime.now()).total_seconds()


def is_ratio(entry):
    return entry.get("mode") == MODE_RATIO


def uses_updown(entry):
    """Vote 👍 / 👎 (majorité, jury ou appel), par opposition au vote avec le logo."""
    return entry.get("mode") in (MODE_RATIO, MODE_JURY, MODE_APPEAL)


def is_jury(entry):
    return entry.get("mode") == MODE_JURY


def is_appeal(entry):
    return entry.get("mode") == MODE_APPEAL


def stake(entry):
    """Quantité en jeu : multipliée pour un appel."""
    if is_appeal(entry):
        return entry.get("stake", entry["amount"] * APPEAL_MULTIPLIER)
    return entry["amount"]


def mentions(user_ids):
    return ", ".join(f"<@{uid}>" for uid in user_ids)


def vote_emoji(entry):
    """Emoji de vote d'une proposition "seuil" : le logo de l'item, mémorisé à la création."""
    if "mode" not in entry:
        return LEGACY_VOTE_EMOJI
    return entry.get("vote_emoji") or ICONS.get(entry["item"], LEGACY_VOTE_EMOJI)


def item_label(entry):
    """Ex. « 🍻 **Tournée ×4** », pour les phrases du bot."""
    return f"{ICONS.get(entry['item'], '❓')} **{entry['item']} ×{stake(entry)}**"


def message_values(entry):
    """Valeurs disponibles dans les phrases de messages.py."""
    return {
        "victim": f"<@{entry['user_id']}>",
        "proposer": f"<@{entry['added_by']}>",
        "item": item_label(entry),
        # Appel : l'appelant est l'ancienne victime (added_by), l'accusateur d'origine est visé (user_id)
        "appellant": f"<@{entry['added_by']}>",
        "respondent": f"<@{entry['user_id']}>",
        "jurors": mentions(entry.get("jurors", [])),
    }


def proposal_description(entry):
    if is_appeal(entry):
        return (
            f"**Vote à la majorité** : {VOTE_UP} donner raison à <@{entry['added_by']}> • "
            f"{VOTE_DOWN} donner raison à <@{entry['user_id']}>.\n"
            f"Le perdant devra {item_label(entry)}. Si l'appel gagne, <@{entry['added_by']}> "
            f"gagne aussi {APPEAL_CREDIT} crédit. Égalité : le BoT'avernier tranche."
        )
    if is_jury(entry):
        return (
            f"**Jury tiré au sort** : {mentions(entry['jurors'])}.\n"
            f"Seuls les jurés peuvent voter : {VOTE_UP} coupable, {VOTE_DOWN} non coupable. "
            f"Verdict dès que les {len(entry['jurors'])} jurés ont voté ; sinon, proposition annulée à la fin du temps."
        )
    if is_ratio(entry):
        return (
            f"**Vote à la majorité** : {VOTE_UP} pour valider, {VOTE_DOWN} pour rejeter.\n"
            "Le résultat sera connu à la fin du temps imparti."
        )
    return f"Cette proposition nécessite **{REQUIRED_VOTES} {vote_emoji(entry)}** pour être validée"


def vote_field_value(entry, seconds):
    if is_jury(entry):
        voted = len(entry["votes_up"]) + len(entry["votes_down"])
        return (
            f"{VOTE_UP} **{len(entry['votes_up'])}** • {VOTE_DOWN} **{len(entry['votes_down'])}** "
            f"• 👨‍⚖️ {voted}/{len(entry['jurors'])} jurés ont voté\n"
            f"⏰ Annulée dans {format_duration(seconds)} si le jury n'a pas fini"
        )
    if uses_updown(entry):
        return (
            f"{VOTE_UP} **{len(entry['votes_up'])}** • {VOTE_DOWN} **{len(entry['votes_down'])}**\n"
            f"⏰ Résultat dans {format_duration(seconds)}"
        )
    return (
        f"**{len(entry['votes'])}/{REQUIRED_VOTES}** votes • Réagissez avec {vote_emoji(entry)}\n"
        f"⏰ Expire dans {format_duration(seconds)}"
    )


def no_pending_embed():
    return discord.Embed(
        title="📭 Aucune proposition",
        description="Il n'y a pas de tournée en attente de validation",
        color=discord.Color.greyple(),
    )


def pending_footer(count):
    return f"{count} proposition(s) en attente"


def build_proposal_embed(title, description, color, entry):
    """Embed commun aux propositions (en cours, validées, annulées)."""
    emoji = ICONS.get(entry["item"], "❓")
    embed = discord.Embed(title=title, description=description, color=color)
    if is_appeal(entry):
        embed.add_field(name="⚔️ Fait appel", value=f"<@{entry['added_by']}>", inline=True)
        embed.add_field(name="🎯 Visé par l'appel", value=f"<@{entry['user_id']}>", inline=True)
        embed.add_field(name=f"{emoji} Enjeu", value=f"**{entry['item']}** ×{stake(entry)}", inline=True)
        if entry["reason"]:
            embed.add_field(name="💬 Raison d'origine", value=f"*{entry['reason']}*", inline=False)
        return embed
    embed.add_field(name="👤 Victime", value=f"<@{entry['user_id']}>", inline=True)
    embed.add_field(name=f"{emoji} Item", value=f"**{entry['item']}** ×{entry['amount']}", inline=True)
    embed.add_field(name="📝 Proposé par", value=f"<@{entry['added_by']}>", inline=True)
    if entry["reason"]:
        embed.add_field(name="💬 Raison", value=f"*{entry['reason']}*", inline=False)
    return embed


def format_voters(user_ids):
    """Liste des votants sous forme de mentions (affichées avec leur nom, sans notification)."""
    if not user_ids:
        return "*Personne*"
    mentions = [f"<@{uid}>" for uid in user_ids]
    text = ", ".join(mentions)
    if len(text) <= 1000:  # Limite Discord : 1024 caractères par field
        return text
    shown = []
    for mention in mentions:
        if len(", ".join(shown + [mention])) > 970:
            break
        shown.append(mention)
    return ", ".join(shown) + f" et {len(mentions) - len(shown)} autre(s)"


def add_ratio_voter_fields(embed, up_ids, down_ids, appeal=False):
    up_label, down_label = ("Pour l'appel", "Contre l'appel") if appeal else ("Pour", "Contre")
    embed.add_field(name=f"{VOTE_UP} {up_label} ({len(up_ids)})", value=format_voters(up_ids), inline=True)
    embed.add_field(name=f"{VOTE_DOWN} {down_label} ({len(down_ids)})", value=format_voters(down_ids), inline=True)


def add_tie_breaker_field(embed, validated):
    """Ligne spéciale : la voix décisive du BoT'avernier en cas d'égalité."""
    choice = f"{VOTE_UP} Pour" if validated else f"{VOTE_DOWN} Contre"
    embed.add_field(name="⚖️ Voix décisive", value=f"🤖 **BoT'avernier** a tranché : {choice}", inline=False)


def add_to_ledger(entry, history_id, votes_for, votes_against=None, tie_breaker=False, extra=None):
    """Ajoute une proposition validée au grand livre (lecture et écriture d'un bloc).

    `votes_against` vaut None pour un vote "seuil" (pas de vote contre possible).
    `tie_breaker` indique que le BoT'avernier a départagé une égalité.
    `history_id` relie la dette à l'historique, pour y enregistrer les paiements."""
    record = {
        "item": entry["item"],
        "amount": entry["amount"],
        "reason": entry["reason"],
        "added_by": entry["added_by"],
        "votes_for": list(votes_for),
        "history_id": history_id,
    }
    if votes_against is not None:
        record["votes_against"] = list(votes_against)
    if tie_breaker:
        record["tie_breaker"] = True
    if extra:
        record.update(extra)

    ledger = load_ledger()
    ledger.setdefault(str(entry["user_id"]), []).append(record)
    save_ledger(ledger)


def register_result(proposal_id, entry, status, votes_for, votes_against=None, tie_breaker=False, extra=None):
    """Enregistre l'issue d'une proposition dans l'historique, et dans le grand livre si validée.

    Si la personne a du crédit, il est utilisé automatiquement sur ses plus anciennes dettes.
    Retourne Counter {item: quantité réglée avec du crédit}."""
    record_proposal(proposal_id, entry, status, votes_for, votes_against, tie_breaker, extra)
    if status != STATUS_VALIDATED:
        return Counter()
    ledger_extra = {"appeal": extra["appeal"]} if extra and "appeal" in extra else None
    add_to_ledger(entry, proposal_id, votes_for, votes_against, tie_breaker, ledger_extra)
    return use_credits_on_debts(entry["user_id"])


def add_credit_used_field(embed, entry, used):
    """Annonce l'utilisation automatique du crédit de la victime."""
    if not used:
        return
    text = pick("credit_used", victim=f"<@{entry['user_id']}>", item=item_totals_text(used))
    remaining = balance(entry["user_id"])
    embed.add_field(name="💳 Crédit utilisé", value=f"{text}\nCrédit restant : {remaining}/{MAX_CREDITS}", inline=False)


def entry_votes(entry):
    """(votes pour, votes contre ou None) d'une proposition en cours."""
    if uses_updown(entry):
        return entry["votes_up"], entry["votes_down"]
    return entry.get("votes", []), None


def proposal_role(guild):
    """Rôle à mentionner à chaque nouvelle proposition (None si non configuré ou introuvable)."""
    if not PROPOSAL_PING_ROLE:
        return None
    role = discord.utils.get(guild.roles, name=PROPOSAL_PING_ROLE)
    if role is None:
        log.warning("Rôle « %s » introuvable sur le serveur, pas de mention", PROPOSAL_PING_ROLE)
    return role


def draw_jurors(guild, exclude):
    """Tire JURY_SIZE membres actifs au sort (hors bots et `exclude`). Liste vide s'il n'y en a pas assez."""
    candidates = []
    for uid in active_since(JURY_ACTIVITY_DAYS):
        member = guild.get_member(uid)
        if member is not None and not member.bot and uid not in exclude:
            candidates.append(uid)
    if len(candidates) < JURY_SIZE:
        return []
    return random.sample(candidates, JURY_SIZE)


# ============================================================
# 🔵 DROIT D'APPEL : bouton persistant sur chaque proposition
# ============================================================
class AppealButton(discord.ui.DynamicItem[discord.ui.Button], template=r"appeal:(?P<pid>[0-9]+)"):
    """Bouton « Je conteste ». Persistant : il fonctionne encore après un redémarrage du bot."""

    def __init__(self, proposal_id):
        super().__init__(
            discord.ui.Button(
                label="Je conteste", emoji="⚔️", style=discord.ButtonStyle.danger,
                custom_id=f"appeal:{proposal_id}",
            )
        )
        self.proposal_id = proposal_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["pid"])

    async def callback(self, interaction: discord.Interaction):
        entry = load_pending().get(self.proposal_id)
        if entry is None or seconds_left(entry) <= 0:
            return await interaction.response.send_message("⌛ Le vote est terminé, trop tard pour contester.", ephemeral=True)
        if interaction.user.id != entry["user_id"]:
            return await interaction.response.send_message(
                f"🚫 Seule la personne visée (<@{entry['user_id']}>) peut contester.", ephemeral=True
            )
        if entry["user_id"] == entry["added_by"]:
            return await interaction.response.send_message("🤔 Tu ne peux pas faire appel contre toi-même.", ephemeral=True)

        doubled = f"{ICONS.get(entry['item'], '❓')} **{entry['item']} ×{entry['amount'] * APPEAL_MULTIPLIER}**"
        embed = discord.Embed(
            title="⚔️ Faire appel ?",
            description=(
                f"Les rôles s'inversent : c'est <@{entry['added_by']}> qui devient la cible, "
                f"et tout le monde vote {VOTE_UP} / {VOTE_DOWN} pendant {format_duration(PROPOSAL_TIMEOUT)}.\n\n"
                f"🏆 **Si tu gagnes** : <@{entry['added_by']}> doit {doubled}, et tu gagnes {APPEAL_CREDIT} crédit.\n"
                f"💀 **Si tu perds** : c'est toi qui dois {doubled}.\n"
                f"⚖️ **Égalité** : le BoT'avernier tranche au hasard.\n\n"
                f"La proposition actuelle sera remplacée par l'appel."
            ),
            color=discord.Color.dark_orange(),
        )
        await interaction.response.send_message(embed=embed, view=ConfirmAppealView(self.proposal_id), ephemeral=True)


class ConfirmAppealView(discord.ui.View):
    def __init__(self, proposal_id):
        super().__init__(timeout=60)
        self.proposal_id = proposal_id

    @discord.ui.button(label="Je conteste !", emoji="⚔️", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.client.get_cog("AddCommand").start_appeal(interaction, self.proposal_id)

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(content="👌 Pas d'appel, la proposition continue.", embed=None, view=None)


# ============================================================
# 🔵 ANNULATION : bouton persistant réservé à l'auteur de la proposition
# ============================================================
class CancelButton(discord.ui.DynamicItem[discord.ui.Button], template=r"cancel:(?P<pid>[0-9]+)"):
    """Bouton « Annuler ». Persistant : il fonctionne encore après un redémarrage du bot."""

    def __init__(self, proposal_id):
        super().__init__(
            discord.ui.Button(
                label="Annuler", emoji="🚫", style=discord.ButtonStyle.secondary,
                custom_id=f"cancel:{proposal_id}",
            )
        )
        self.proposal_id = proposal_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["pid"])

    async def callback(self, interaction: discord.Interaction):
        entry = load_pending().get(self.proposal_id)
        if entry is None or seconds_left(entry) <= 0:
            return await interaction.response.send_message("⌛ Le vote est déjà terminé.", ephemeral=True)
        if interaction.user.id != entry["added_by"]:
            return await interaction.response.send_message(
                f"🚫 Seule la personne qui a proposé la tournée (<@{entry['added_by']}>) peut l'annuler.",
                ephemeral=True,
            )
        await interaction.response.send_message(
            f"Annuler ta proposition {item_label(entry)} contre <@{entry['user_id']}> ?",
            view=ConfirmCancelView(self.proposal_id),
            ephemeral=True,
        )


class ConfirmCancelView(discord.ui.View):
    def __init__(self, proposal_id):
        super().__init__(timeout=60)
        self.proposal_id = proposal_id

    @discord.ui.button(label="Oui, annuler", emoji="🚫", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.client.get_cog("AddCommand").withdraw_proposal(interaction, self.proposal_id)

    @discord.ui.button(label="Non, garder", style=discord.ButtonStyle.secondary)
    async def keep(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(content="👌 La proposition continue.", view=None)


def proposal_view(proposal_id):
    """Boutons d'une proposition en cours : appel (personne visée) et annulation (auteur)."""
    view = discord.ui.View(timeout=None)
    view.add_item(AppealButton(proposal_id))
    view.add_item(CancelButton(proposal_id))
    return view


# ============================================================
# 🔵 MODAL : Raison
# ============================================================
class ReasonModal(discord.ui.Modal, title="Ajouter une raison"):
    reason = discord.ui.TextInput(
        label="Raison (optionnelle)",
        placeholder="Pourquoi cette tournée ? (max 100 caractères)",
        max_length=100,
        required=False,
    )

    def __init__(self, user, item, amount, original_view):
        super().__init__()
        self.target_user = user
        self.item = item
        self.amount = amount
        self.original_view = original_view

    async def on_submit(self, interaction: discord.Interaction):
        # Marqué comme utilisé seulement à la validation : fermer la fenêtre permet de réessayer
        if self.original_view.proposal_sent:
            return await interaction.response.send_message(
                "⚠️ Vous avez déjà proposé cette tournée !", ephemeral=True
            )
        self.original_view.proposal_sent = True
        self.original_view.disable_button()

        proposal_id = str(interaction.id)
        now = datetime.now()
        entry = {
            "user_id": self.target_user.id,
            "item": self.item,
            "amount": self.amount,
            "reason": self.reason.value or None,
            "added_by": interaction.user.id,
            "timestamp": now.isoformat(),
            "expires_at": (now + timedelta(seconds=PROPOSAL_TIMEOUT)).isoformat(),
            "message_id": None,
            "channel_id": None,
        }
        mode = random.choice(VOTE_MODES)
        jurors = []
        if mode == MODE_JURY:
            jurors = draw_jurors(interaction.guild, {self.target_user.id, interaction.user.id})
            if not jurors:  # Pas assez de membres actifs : un autre mode est tiré
                mode = random.choice([m for m in VOTE_MODES if m != MODE_JURY] or [MODE_RATIO])

        if mode == MODE_THRESHOLD:
            entry.update(mode=MODE_THRESHOLD, votes=[], vote_emoji=ICONS.get(self.item, LEGACY_VOTE_EMOJI))
            reactions = [vote_emoji(entry)]
        else:
            entry.update(mode=mode, votes_up=[], votes_down=[])
            if mode == MODE_JURY:
                entry["jurors"] = jurors
            reactions = [VOTE_UP, VOTE_DOWN]

        intro = pick("jury_new" if is_jury(entry) else "proposal_new", **message_values(entry))
        embed = build_proposal_embed(
            "⏳ Proposition de Tournée",
            f"{intro}\n\n{proposal_description(entry)}",
            discord.Color.orange(),
            entry,
        )
        embed.add_field(name=VOTE_FIELD_NAME, value=vote_field_value(entry, PROPOSAL_TIMEOUT), inline=False)
        embed.set_footer(text=f"ID: {proposal_id} • La personne visée peut contester ⚔️, l'auteur peut annuler 🚫")

        # Mentions (hors embed, sinon personne n'est notifié) : rôle configuré et jurés
        role = proposal_role(interaction.guild)
        content = []
        if role:
            content.append(f"{role.mention} Nouvelle proposition !")
        if jurors:
            content.append(f"👨‍⚖️ Jurés convoqués : {mentions(jurors)}")
        await interaction.response.send_message(
            content="\n".join(content) or None,
            embed=embed,
            view=proposal_view(proposal_id),
            allowed_mentions=discord.AllowedMentions(
                roles=[role] if role else [], users=[discord.Object(id=j) for j in jurors]
            ),
        )
        message = await interaction.original_response()

        # Enregistrement une fois le message connu (rechargement du fichier pour ne rien écraser)
        entry["message_id"] = message.id
        entry["channel_id"] = message.channel.id
        pending = load_pending()
        pending[proposal_id] = entry
        save_pending(pending)

        for emoji in reactions:
            await message.add_reaction(emoji)
        interaction.client.get_cog("AddCommand").start_timers(proposal_id)


# ============================================================
# 🔵 VIEW : Sélection item + quantité
# ============================================================
class AddView(discord.ui.View):
    def __init__(self, user):
        super().__init__(timeout=120)
        self.target_user = user
        self.selected_item = None
        self.selected_amount = None
        self.proposal_sent = False

    @discord.ui.select(
        placeholder="Choisir un item",
        options=[
            discord.SelectOption(label="Tournée", description="Une tournée de boissons", emoji=ICONS["Tournée"], value="Tournée"),
            discord.SelectOption(label="Viennoiserie", description="Des croissants, pains au chocolat...", emoji=ICONS["Viennoiserie"], value="Viennoiserie"),
            discord.SelectOption(label="Kebab", description="Un bon kebab", emoji=ICONS["Kebab"], value="Kebab"),
            discord.SelectOption(label="Café", description="Un café", emoji=ICONS["Café"], value="Café"),
        ],
    )
    async def item_select(self, interaction: discord.Interaction, select: discord.ui.Select):
        self.selected_item = select.values[0]
        await interaction.response.defer()

    @discord.ui.select(
        placeholder="Choisir la quantité",
        options=[
            discord.SelectOption(label=f"×{i}", value=str(i))
            for i in range(1, MAX_ADD_AMOUNT + 1)
        ],
    )
    async def amount_select(self, interaction: discord.Interaction, select: discord.ui.Select):
        self.selected_amount = int(select.values[0])
        await interaction.response.defer()

    @discord.ui.button(label="Proposer", style=discord.ButtonStyle.green, emoji="✅")
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.proposal_sent:
            return await interaction.response.send_message(
                "⚠️ Vous avez déjà proposé cette tournée !", ephemeral=True
            )

        if not self.selected_item or not self.selected_amount:
            return await interaction.response.send_message(
                "⚠️ Sélectionne **l'item et la quantité** avant de continuer !", ephemeral=True
            )

        await interaction.response.send_modal(
            ReasonModal(self.target_user, self.selected_item, self.selected_amount, self)
        )

    def disable_button(self):
        """Désactive le bouton après utilisation"""
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True


# ============================================================
# 🔵 COG
# ============================================================
class AddCommand(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.timers = {}  # proposal_id -> [tâche d'expiration, tâche de mise à jour]
        self.live_tasks = set()  # Actualisations en cours de /dashboardpending
        self.resume_task = None

    async def cog_load(self):
        self.bot.add_dynamic_items(AppealButton, CancelButton)
        self.resume_task = asyncio.create_task(self.resume_pending_proposals())

    async def cog_unload(self):
        self.bot.remove_dynamic_items(AppealButton, CancelButton)
        if self.resume_task:
            self.resume_task.cancel()
        for proposal_id in list(self.timers):
            self.stop_timers(proposal_id)
        for task in list(self.live_tasks):
            task.cancel()

    @commands.Cog.listener()
    async def on_message(self, message):
        """Retient la date du dernier message de chaque membre (pour le tirage des jurés)."""
        if message.guild and not message.author.bot:
            touch(message.author.id)

    # ---------------------------------------------------------
    # Minuteurs
    # ---------------------------------------------------------
    async def resume_pending_proposals(self):
        """Relance les minuteurs des propositions en attente après un redémarrage du bot."""
        await self.bot.wait_until_ready()
        pending = load_pending()
        for proposal_id in pending:
            self.start_timers(proposal_id)
        if pending:
            log.info("%d proposition(s) en attente reprise(s)", len(pending))

    def start_timers(self, proposal_id):
        if proposal_id in self.timers:
            return
        self.timers[proposal_id] = [
            asyncio.create_task(self.check_proposal_expiration(proposal_id)),
            asyncio.create_task(self.update_proposal_timer(proposal_id)),
        ]

    def stop_timers(self, proposal_id):
        current = asyncio.current_task()
        for task in self.timers.pop(proposal_id, []):
            if task is not current:
                task.cancel()

    async def fetch_proposal_message(self, entry):
        channel = self.bot.get_channel(entry["channel_id"]) or await self.bot.fetch_channel(entry["channel_id"])
        return await channel.fetch_message(entry["message_id"])

    async def refresh_vote_field(self, message, entry):
        embed = message.embeds[0]
        embed.set_field_at(
            -1,
            name=VOTE_FIELD_NAME,
            value=vote_field_value(entry, seconds_left(entry)),
            inline=False,
        )
        await message.edit(embed=embed)

    async def count_ratio_votes(self, message):
        """Compte les 👍 / 👎 directement sur le message (fiable même si le bot a été éteint).

        Les bots sont ignorés, et une personne ayant réagi avec les deux ne compte pour aucun camp.
        Retourne (identifiants pour, identifiants contre)."""
        voters = {VOTE_UP: [], VOTE_DOWN: []}
        for reaction in message.reactions:
            emoji = str(reaction.emoji)
            if emoji in voters:
                async for user in reaction.users():
                    if not user.bot and user.id not in voters[emoji]:
                        voters[emoji].append(user.id)
        both = set(voters[VOTE_UP]) & set(voters[VOTE_DOWN])
        return (
            [uid for uid in voters[VOTE_UP] if uid not in both],
            [uid for uid in voters[VOTE_DOWN] if uid not in both],
        )

    async def check_proposal_expiration(self, proposal_id):
        """À l'expiration : annule une proposition "seuil", ou dépouille un vote à la majorité."""
        entry = load_pending().get(proposal_id)
        if entry is None:
            return
        await asyncio.sleep(max(0, seconds_left(entry)))

        # Rechargement juste avant modification pour ne pas écraser d'autres changements
        pending = load_pending()
        entry = pending.pop(proposal_id, None)
        if entry is None:
            return  # Validée entre-temps
        save_pending(pending)
        self.stop_timers(proposal_id)

        try:
            message = await self.fetch_proposal_message(entry)
        except Exception as e:
            log.warning("Impossible de récupérer la proposition expirée %s : %s", proposal_id, e)
            message = None

        verdict = None
        if is_appeal(entry):
            embed, verdict = await self.resolve_appeal(proposal_id, entry, message)
        elif is_jury(entry):
            # Le jury n'a pas fini à temps (sinon le verdict serait déjà tombé) : annulée
            embed, verdict = self.resolve_jury(proposal_id, entry, complete=False)
        elif is_ratio(entry):
            embed, verdict = await self.resolve_ratio_vote(proposal_id, entry, message)
        else:
            register_result(proposal_id, entry, STATUS_CANCELLED, entry["votes"])
            embed = build_proposal_embed(
                "❌ Tournée Annulée",
                pick("threshold_cancelled", **message_values(entry)),
                discord.Color.red(),
                entry,
            )
            embed.add_field(name="🗳️ Votants", value=format_voters(entry["votes"]), inline=False)
            embed.set_footer(text=f"Expiré avec {len(entry['votes'])}/{REQUIRED_VOTES} votes")

        await self.publish_result(proposal_id, entry, message, embed, verdict)

    async def publish_result(self, proposal_id, entry, message, embed, verdict):
        """Met à jour le message de la proposition et annonce le verdict en réponse."""
        if message is None:
            return
        try:
            await message.edit(embed=embed, view=None)
            await message.clear_reactions()
        except discord.HTTPException as e:
            log.warning("Impossible de mettre à jour la proposition terminée %s : %s", proposal_id, e)

        # Une modification de message ne notifie personne : on annonce le verdict en réponse.
        # Les mentions sont hors de l'embed, sinon personne ne serait notifié.
        if verdict:
            notified = [entry["user_id"]] + ([entry["added_by"]] if is_appeal(entry) else [])
            try:
                await message.reply(
                    content=f"🔔 {mentions(notified)}, le verdict est tombé !",
                    embed=verdict,
                    mention_author=False,
                )
            except discord.HTTPException as e:
                log.warning("Impossible d'annoncer le résultat de %s : %s", proposal_id, e)

    async def counted_votes(self, entry, message):
        """Votes 👍 / 👎 comptés sur le message (repli sur les votes enregistrés)."""
        up_ids, down_ids = entry["votes_up"], entry["votes_down"]
        if message is not None:
            try:
                up_ids, down_ids = await self.count_ratio_votes(message)
            except discord.HTTPException as e:
                log.warning("Comptage des réactions impossible, utilisation des votes enregistrés : %s", e)
        return up_ids, down_ids

    async def resolve_ratio_vote(self, proposal_id, entry, message):
        up_ids, down_ids = await self.counted_votes(entry, message)
        return self.resolve_majority(proposal_id, entry, up_ids, down_ids)

    def resolve_jury(self, proposal_id, entry, complete):
        """Jury : verdict si tous les jurés ont voté, sinon proposition annulée."""
        jurors = set(entry["jurors"])
        up_ids = [u for u in entry["votes_up"] if u in jurors]
        down_ids = [u for u in entry["votes_down"] if u in jurors]
        if complete:
            return self.resolve_majority(proposal_id, entry, up_ids, down_ids)

        register_result(proposal_id, entry, STATUS_CANCELLED, up_ids, down_ids, extra={"jurors": entry["jurors"]})
        voted = len(up_ids) + len(down_ids)
        embed = build_proposal_embed(
            "❌ Tournée Annulée", pick("jury_incomplete", **message_values(entry)), discord.Color.red(), entry
        )
        add_ratio_voter_fields(embed, up_ids, down_ids)
        absent = [j for j in entry["jurors"] if j not in up_ids and j not in down_ids]
        embed.add_field(name="😴 Jurés absents", value=format_voters(absent), inline=False)
        embed.set_footer(text=f"Jury incomplet : {voted}/{len(entry['jurors'])} votes")
        return embed, None

    def resolve_majority(self, proposal_id, entry, up_ids, down_ids):
        """Décide d'un vote 👍 / 👎 (majorité ou jury). Retourne (embed de la proposition, embed du verdict)."""
        up, down = len(up_ids), len(down_ids)
        tie = up == down
        jury = is_jury(entry)

        values = message_values(entry)
        if tie:
            validated = random.choice([True, False])
            # 0 – 0 : personne n'a voté, phrases dédiées
            prefix = "empty" if up == 0 else "tie"
            description = pick(f"{prefix}_{'validated' if validated else 'rejected'}", **values)
            verdict_text = f"{description}\n\nProposition : {values['item']}"
        else:
            validated = up > down
            kind = "jury" if jury else "majority"
            description = pick(f"{kind}_{'validated' if validated else 'rejected'}", **values)
            verdict_text = description

        credit_used = register_result(
            proposal_id, entry, STATUS_VALIDATED if validated else STATUS_REJECTED,
            up_ids, down_ids, tie_breaker=tie, extra={"jurors": entry["jurors"]} if jury else None,
        )
        if validated:
            embed = build_proposal_embed("✅ Tournée Validée !", description, discord.Color.green(), entry)
        else:
            embed = build_proposal_embed("❌ Tournée Rejetée", description, discord.Color.red(), entry)

        score = f"{VOTE_UP} {up} – {VOTE_DOWN} {down}"
        add_ratio_voter_fields(embed, up_ids, down_ids)
        embed.set_footer(text=f"Résultat du vote : {score}")
        log.info("Vote %s %s : %d-%d → %s", entry.get("mode"), entry.get("message_id"), up, down,
                 "validé" if validated else "rejeté")

        # Embed du verdict : doré en cas d'égalité, sinon vert / rouge
        if tie:
            color = discord.Color.gold()
        else:
            color = discord.Color.green() if validated else discord.Color.red()
        verdict = discord.Embed(title="🔔 Verdict du vote", description=verdict_text, color=color)
        add_ratio_voter_fields(verdict, up_ids, down_ids)
        verdict.set_footer(text=f"Score final : {score}")

        if tie:
            add_tie_breaker_field(embed, validated)
            add_tie_breaker_field(verdict, validated)
        add_credit_used_field(embed, entry, credit_used)
        add_credit_used_field(verdict, entry, credit_used)
        if jury:
            verdict.add_field(name="👨‍⚖️ Jury", value=format_voters(entry["jurors"]), inline=False)
        return embed, verdict

    async def resolve_appeal(self, appeal_id, entry, message):
        """Décide d'un appel. Le perdant doit la quantité multipliée ; l'appelant gagnant reçoit un crédit."""
        up_ids, down_ids = await self.counted_votes(entry, message)
        up, down = len(up_ids), len(down_ids)
        tie = up == down
        won = random.choice([True, False]) if tie else up > down

        appellant, respondent = entry["added_by"], entry["user_id"]
        key = ("appeal_tie_" if tie else "appeal_") + ("won" if won else "lost")
        description = pick(key, **message_values(entry))

        # La dette : le perdant doit la quantité multipliée. Les votes "pour" sont ceux du camp gagnant.
        debt = {
            "user_id": respondent if won else appellant,
            "added_by": appellant if won else respondent,
            "item": entry["item"],
            "amount": stake(entry),
            "reason": entry["reason"],
            "timestamp": entry["timestamp"],
            "mode": MODE_APPEAL,
        }
        votes_for, votes_against = (up_ids, down_ids) if won else (down_ids, up_ids)
        credit_used = register_result(
            appeal_id, debt, STATUS_VALIDATED, votes_for, votes_against, tie_breaker=tie,
            extra={"appeal": {"appellant": appellant, "respondent": respondent, "won": won}},
        )

        reward = None
        if won:
            acquitted, credited, _ = deliver(appellant, self.bot.user.id, APPEAL_CREDIT, "⚔️ Crédit gagné en appel")
            log_event(KIND_APPEAL, respondent, appellant, acquitted, credited)
            if credited:
                reward = f"<@{appellant}> gagne **{credited} crédit** ({balance(appellant)}/{MAX_CREDITS})"
            elif acquitted:
                reward = f"Le crédit gagné par <@{appellant}> règle sa plus ancienne dette : {item_totals_text(acquitted)}"
            else:
                reward = f"<@{appellant}> a déjà {MAX_CREDITS}/{MAX_CREDITS} crédits : la récompense est perdue"

        title = "🏆 Appel gagné !" if won else "💀 Appel perdu"
        color = discord.Color.gold() if tie else (discord.Color.green() if won else discord.Color.red())
        score = f"{VOTE_UP} {up} – {VOTE_DOWN} {down}"
        result = f"<@{debt['user_id']}> doit {item_label(entry)}"

        embed = build_proposal_embed(title, description, color, entry)
        verdict = discord.Embed(title="🔔 Verdict de l'appel", description=description, color=color)
        for target in (embed, verdict):
            target.add_field(name="📌 Résultat", value=result, inline=False)
            add_ratio_voter_fields(target, up_ids, down_ids, appeal=True)
            if tie:
                add_tie_breaker_field(target, won)
            if reward:
                target.add_field(name="⚔️ Récompense", value=reward, inline=False)
            add_credit_used_field(target, debt, credit_used)
        embed.set_footer(text=f"Résultat de l'appel : {score}")
        verdict.set_footer(text=f"Score final : {score}")
        log.info("Appel %s : %d-%d → %s", appeal_id, up, down, "gagné" if won else "perdu")
        return embed, verdict

    async def withdraw_proposal(self, interaction, proposal_id):
        """Annulation d'une proposition en cours par son auteur."""
        pending = load_pending()
        entry = pending.pop(proposal_id, None)
        if entry is None or seconds_left(entry) <= 0:
            return await interaction.response.edit_message(content="⌛ Trop tard, le vote est déjà terminé.", view=None)
        save_pending(pending)
        self.stop_timers(proposal_id)

        votes_for, votes_against = entry_votes(entry)
        extra = {"withdrawn": True}
        if is_jury(entry):
            extra["jurors"] = entry["jurors"]
        record_proposal(proposal_id, entry, STATUS_CANCELLED, votes_for, votes_against, extra=extra)
        await interaction.response.edit_message(content="🚫 Proposition annulée.", view=None)

        embed = build_proposal_embed(
            "🚫 Tournée Annulée",
            pick("proposal_withdrawn", **message_values(entry)),
            discord.Color.dark_grey(),
            entry,
        )
        embed.set_footer(text="Annulée par son auteur")
        try:
            message = await self.fetch_proposal_message(entry)
            await message.edit(content=None, embed=embed, view=None)
            await message.clear_reactions()
        except discord.HTTPException as e:
            log.warning("Impossible de fermer la proposition annulée %s : %s", proposal_id, e)

    async def start_appeal(self, interaction, proposal_id):
        """Remplace une proposition en cours par un appel (rôles inversés, vote 👍 / 👎 ouvert à tous)."""
        pending = load_pending()
        entry = pending.get(proposal_id)
        if entry is None or seconds_left(entry) <= 0 or is_appeal(entry):
            return await interaction.response.edit_message(
                content="⌛ Trop tard, le vote est déjà terminé.", embed=None, view=None
            )

        appeal_id = str(interaction.id)
        now = datetime.now()
        appeal = {
            "user_id": entry["added_by"],      # Rôles inversés : l'accusateur devient la cible
            "added_by": entry["user_id"],      # et la victime devient l'accusateur
            "item": entry["item"],
            "amount": entry["amount"],
            "reason": entry["reason"],
            "timestamp": now.isoformat(),
            "expires_at": (now + timedelta(seconds=PROPOSAL_TIMEOUT)).isoformat(),
            "message_id": None,
            "channel_id": entry["channel_id"],
            "mode": MODE_APPEAL,
            "votes_up": [],
            "votes_down": [],
            "original_id": proposal_id,
            "stake": entry["amount"] * APPEAL_MULTIPLIER,
        }
        # Remplacement d'un bloc (pas d'attente entre lecture et écriture)
        del pending[proposal_id]
        pending[appeal_id] = appeal
        save_pending(pending)
        self.stop_timers(proposal_id)

        votes_for, votes_against = entry_votes(entry)
        extra = {"appealed": True}
        if is_jury(entry):
            extra["jurors"] = entry["jurors"]
        record_proposal(proposal_id, entry, STATUS_CANCELLED, votes_for, votes_against, extra=extra)

        await interaction.response.edit_message(content="⚔️ Ton appel est lancé !", embed=None, view=None)

        embed = build_proposal_embed(
            "⚔️ Appel en cours",
            f"{pick('appeal_new', **message_values(appeal))}\n\n{proposal_description(appeal)}",
            discord.Color.dark_orange(),
            appeal,
        )
        embed.add_field(name=VOTE_FIELD_NAME, value=vote_field_value(appeal, PROPOSAL_TIMEOUT), inline=False)
        embed.set_footer(text=f"ID: {appeal_id}")

        role = proposal_role(interaction.guild)
        content = f"⚔️ <@{appeal['added_by']}> fait appel ! <@{appeal['user_id']}>, les rôles s'inversent."
        if role:
            content = f"{role.mention} {content}"
        allowed = discord.AllowedMentions(
            roles=[role] if role else [],
            users=[discord.Object(id=appeal["user_id"]), discord.Object(id=appeal["added_by"])],
        )

        try:
            original = await self.fetch_proposal_message(entry)
        except Exception as e:
            log.warning("Message de la proposition contestée %s introuvable : %s", proposal_id, e)
            original = None

        if original is not None:
            message = await original.reply(content=content, embed=embed, allowed_mentions=allowed)
        else:
            channel = self.bot.get_channel(entry["channel_id"]) or await self.bot.fetch_channel(entry["channel_id"])
            message = await channel.send(content=content, embed=embed, allowed_mentions=allowed)

        pending = load_pending()
        if appeal_id in pending:
            pending[appeal_id]["message_id"] = message.id
            pending[appeal_id]["channel_id"] = message.channel.id
            save_pending(pending)
        for emoji in (VOTE_UP, VOTE_DOWN):
            await message.add_reaction(emoji)
        self.start_timers(appeal_id)

        if original is not None:
            closed = build_proposal_embed(
                "⚔️ Tournée Contestée",
                f"<@{entry['user_id']}> a fait appel ! Le vote continue ici : {message.jump_url}",
                discord.Color.dark_orange(),
                entry,
            )
            try:
                await original.edit(content=None, embed=closed, view=None)
                await original.clear_reactions()
            except discord.HTTPException as e:
                log.warning("Impossible de fermer la proposition contestée %s : %s", proposal_id, e)

    async def update_proposal_timer(self, proposal_id):
        """Met à jour le temps restant toutes les minutes"""
        while True:
            await asyncio.sleep(TIMER_REFRESH)

            entry = load_pending().get(proposal_id)
            if entry is None or seconds_left(entry) <= 0:
                return  # Proposition validée, ou expiration gérée ailleurs

            try:
                message = await self.fetch_proposal_message(entry)
                await self.refresh_vote_field(message, entry)
            except discord.NotFound:
                log.warning("Message de la proposition %s introuvable, arrêt du minuteur", proposal_id)
                return
            except Exception as e:
                log.warning("Impossible de mettre à jour le minuteur de %s : %s", proposal_id, e)

    # ---------------------------------------------------------
    # Votes
    # ---------------------------------------------------------
    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload):
        await self.handle_vote(payload, added=True)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload):
        await self.handle_vote(payload, added=False)

    async def handle_vote(self, payload, added):
        if payload.user_id == self.bot.user.id:
            return

        pending = load_pending()
        proposal_id = next(
            (pid for pid, data in pending.items() if data.get("message_id") == payload.message_id),
            None,
        )
        if proposal_id is None:
            return

        entry = pending[proposal_id]
        if seconds_left(entry) <= 0:
            return

        emoji = str(payload.emoji)
        user_id = payload.user_id
        validated = False
        jury_done = False
        reaction_to_remove = None  # Vote opposé à retirer (un seul camp par personne)

        # Jury : seuls les jurés peuvent voter, les autres réactions sont retirées
        if is_jury(entry) and user_id not in entry["jurors"]:
            if added and emoji in (VOTE_UP, VOTE_DOWN):
                try:
                    message = await self.fetch_proposal_message(entry)
                    await message.remove_reaction(emoji, discord.Object(id=user_id))
                except discord.HTTPException as e:
                    log.warning("Impossible de retirer le vote d'un non-juré : %s", e)
            return

        # Toutes les modifications des fichiers sont faites d'un bloc, sans attente entre lecture et écriture
        if uses_updown(entry):
            if emoji == VOTE_UP:
                mine, other, other_emoji = "votes_up", "votes_down", VOTE_DOWN
            elif emoji == VOTE_DOWN:
                mine, other, other_emoji = "votes_down", "votes_up", VOTE_UP
            else:
                return

            if added:
                if user_id in entry[mine]:
                    return
                entry[mine].append(user_id)
                if user_id in entry[other]:
                    entry[other].remove(user_id)
                    reaction_to_remove = other_emoji
            else:
                if user_id not in entry[mine]:
                    return
                entry[mine].remove(user_id)
            if is_jury(entry):
                jury_done = len(entry["votes_up"]) + len(entry["votes_down"]) >= len(entry["jurors"])
        else:
            if emoji != vote_emoji(entry):
                return
            if added:
                if user_id in entry["votes"]:
                    return
                entry["votes"].append(user_id)
                validated = len(entry["votes"]) >= REQUIRED_VOTES
            else:
                if user_id not in entry["votes"]:
                    return
                entry["votes"].remove(user_id)

        credit_used = None
        if validated or jury_done:
            del pending[proposal_id]
        if validated:
            credit_used = register_result(proposal_id, entry, STATUS_VALIDATED, entry["votes"])
        save_pending(pending)

        if jury_done:
            self.stop_timers(proposal_id)
            try:
                message = await self.fetch_proposal_message(entry)
            except discord.HTTPException as e:
                log.warning("Message du jury %s introuvable : %s", proposal_id, e)
                message = None
            embed, verdict = self.resolve_jury(proposal_id, entry, complete=True)
            await self.publish_result(proposal_id, entry, message, embed, verdict)
            return

        try:
            message = await self.fetch_proposal_message(entry)
            if validated:
                self.stop_timers(proposal_id)
                embed = build_proposal_embed(
                    "✅ Tournée Validée !",
                    pick("threshold_validated", **message_values(entry)),
                    discord.Color.green(),
                    entry,
                )
                embed.add_field(name="🗳️ Votants", value=format_voters(entry["votes"]), inline=False)
                add_credit_used_field(embed, entry, credit_used)
                embed.set_footer(text=f"Validé avec {len(entry['votes'])} votes")
                await message.edit(embed=embed, view=None)
                await message.clear_reactions()
            else:
                if reaction_to_remove:
                    await message.remove_reaction(reaction_to_remove, discord.Object(id=user_id))
                await self.refresh_vote_field(message, entry)
        except discord.HTTPException as e:
            log.warning("Impossible de mettre à jour la proposition %s : %s", proposal_id, e)

    # ---------------------------------------------------------
    # Commandes
    # ---------------------------------------------------------
    @app_commands.command(name="add", description="Proposer une tournée pour quelqu'un")
    @app_commands.describe(user="La personne qui doit la tournée")
    @app_commands.guild_only()
    async def add(self, interaction: discord.Interaction, user: discord.User):
        embed = discord.Embed(
            title="➕ Nouvelle Proposition",
            description=(
                f"Proposer une tournée pour **{user.mention}**\n\nChoisis l'item et la quantité :\n"
                f"*🎲 Le mode de vote (logo, majorité 👍 / 👎 ou jury) sera tiré au sort. La personne visée pourra faire appel ⚔️.*"
            ),
            color=discord.Color.blurple(),
        )
        await interaction.response.send_message(embed=embed, view=AddView(user), ephemeral=True)

    @app_commands.command(name="dashboardpending", description="Affiche les propositions en attente de validation")
    @app_commands.guild_only()
    async def dashboardpending(self, interaction: discord.Interaction):
        if not load_pending():
            return await interaction.response.send_message(embed=no_pending_embed(), ephemeral=True)

        await interaction.response.defer()

        pages, count = await self.build_pending_pages(interaction.guild)
        if not pages:  # Dernière proposition validée ou expirée entre-temps
            return await interaction.followup.send(embed=no_pending_embed())

        message, view = await send_paginated(
            interaction, pages, pending_footer(count), view_timeout=LIVE_DASHBOARD_DURATION
        )

        task = asyncio.create_task(self.live_refresh_pending(interaction.guild, message, view))
        self.live_tasks.add(task)
        task.add_done_callback(self.live_tasks.discard)

    async def live_refresh_pending(self, guild, message, view):
        """Actualise le message de /dashboardpending chaque minute (temps restant, votes, propositions terminées)."""
        elapsed = 0
        # On s'arrête avant la limite des 15 minutes imposée par Discord
        while elapsed + TIMER_REFRESH < LIVE_DASHBOARD_DURATION:
            await asyncio.sleep(TIMER_REFRESH)
            elapsed += TIMER_REFRESH
            if view.closed:
                return

            try:
                pages, count = await self.build_pending_pages(guild)
                if not pages:
                    await message.edit(embed=no_pending_embed(), view=None)
                    return

                apply_footers(pages, pending_footer(count))
                view.set_pages(pages)
                await message.edit(embed=pages[view.page], view=view if len(pages) > 1 else None)
            except discord.NotFound:
                return  # Message supprimé
            except discord.HTTPException as e:
                log.warning("Impossible d'actualiser /dashboardpending : %s", e)

    async def build_pending_pages(self, guild):
        """Construit les pages de /dashboardpending. Retourne (pages, nombre de propositions)."""
        pending = load_pending()
        if not pending:
            return [], 0

        pager = EmbedPaginator(
            "⏳ Propositions en Attente",
            f"*Mode de vote tiré au sort : {REQUIRED_VOTES} vote(s) requis avec le logo, "
            f"vote à la majorité 👍 / 👎, ou jury de {JURY_SIZE} membres actifs*",
            discord.Color.orange(),
        )

        for entry in pending.values():
            user = guild.get_member(entry["user_id"]) or await self.bot.fetch_user(entry["user_id"])
            emoji = ICONS.get(entry["item"], "❓")
            time_left = format_duration(seconds_left(entry))

            up_down = f"{VOTE_UP} {len(entry.get('votes_up', []))} • {VOTE_DOWN} {len(entry.get('votes_down', []))}"
            if is_appeal(entry):
                votes = f"**Appel :** {up_down} \u2009• \u2009⏰ Résultat dans {time_left}"
            elif is_jury(entry):
                voted = len(entry["votes_up"]) + len(entry["votes_down"])
                votes = (
                    f"**Jury :** {up_down} ({voted}/{len(entry['jurors'])} ont voté) \u2009• \u2009⏰ {time_left}\n"
                    f"**Jurés :** {mentions(entry['jurors'])}"
                )
            elif is_ratio(entry):
                votes = (
                    f"**Majorité :** {VOTE_UP} {len(entry['votes_up'])} • {VOTE_DOWN} {len(entry['votes_down'])}"
                    f" \u2009• \u2009⏰ Résultat dans {time_left}"
                )
            else:
                votes = (
                    f"**Votes :** {len(entry['votes'])}/{REQUIRED_VOTES} {vote_emoji(entry)}"
                    f" \u2009• \u2009⏰ {time_left}"
                )

            if is_appeal(entry):
                field_name = f"⚔️ Appel : {emoji} {entry['item']} ×{stake(entry)} en jeu contre {user.display_name}"
                field_value = f"{votes}\n**Fait appel :** <@{entry['added_by']}>"
            else:
                field_name = f"{emoji} {entry['item']} ×{entry['amount']} pour {user.display_name}"
                field_value = f"{votes}\n**Par :** <@{entry['added_by']}>"
            if entry["reason"]:
                field_value += f"\n**Raison :** *{entry['reason']}*"
            if entry.get("channel_id") and entry.get("message_id"):
                url = f"https://discord.com/channels/{guild.id}/{entry['channel_id']}/{entry['message_id']}"
                field_value += f"\n[🗳️ Aller voter]({url})"

            pager.add_field(field_name, field_value, inline=False)

        return pager.pages, len(pending)


async def setup(bot):
    await bot.add_cog(AddCommand(bot))
