# add_command.py

import asyncio
import logging
import random
from datetime import datetime, timedelta

import discord
from discord import app_commands
from discord.ext import commands

from messages import pick
from utils import (
    ICONS,
    EmbedPaginator,
    apply_footers,
    format_duration,
    load_ledger,
    load_pending,
    save_ledger,
    save_pending,
    send_paginated,
)

log = logging.getLogger(__name__)

# ------------------------------------------------------------
# Règles de vote
#   - Quantité 1 à 3 : vote "seuil"  → validée dès REQUIRED_VOTES réactions avec l'emoji de l'item
#   - Quantité 4 à 5 : vote "ratio"  → 👍 / 👎, décision à l'expiration (égalité : le bot tranche)
# ------------------------------------------------------------
REQUIRED_VOTES = 1        # Votes nécessaires pour une proposition de 1 à 3 (4 en production)
RATIO_MIN_AMOUNT = 4      # À partir de cette quantité, la proposition passe en vote à la majorité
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
# Les phrases du bot (une tirée au hasard par action) sont dans messages.py


# ============================================================
# 🔵 HELPERS
# ============================================================
def seconds_left(entry):
    return (datetime.fromisoformat(entry["expires_at"]) - datetime.now()).total_seconds()


def is_ratio(entry):
    return entry.get("mode") == MODE_RATIO


def vote_emoji(entry):
    """Emoji de vote d'une proposition "seuil" : le logo de l'item, mémorisé à la création."""
    if "mode" not in entry:
        return LEGACY_VOTE_EMOJI
    return entry.get("vote_emoji") or ICONS.get(entry["item"], LEGACY_VOTE_EMOJI)


def item_label(entry):
    """Ex. « 🍻 **Tournée ×4** », pour les phrases du bot."""
    return f"{ICONS.get(entry['item'], '❓')} **{entry['item']} ×{entry['amount']}**"


def message_values(entry):
    """Valeurs disponibles dans les phrases de messages.py."""
    return {
        "victim": f"<@{entry['user_id']}>",
        "proposer": f"<@{entry['added_by']}>",
        "item": item_label(entry),
    }


def proposal_description(entry):
    if is_ratio(entry):
        return (
            f"**Vote à la majorité** : {VOTE_UP} pour valider, {VOTE_DOWN} pour rejeter.\n"
            "Le résultat sera connu à la fin du temps imparti."
        )
    return f"Cette proposition nécessite **{REQUIRED_VOTES} {vote_emoji(entry)}** pour être validée"


def vote_field_value(entry, seconds):
    if is_ratio(entry):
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


def add_ratio_voter_fields(embed, up_ids, down_ids):
    embed.add_field(name=f"{VOTE_UP} Pour ({len(up_ids)})", value=format_voters(up_ids), inline=True)
    embed.add_field(name=f"{VOTE_DOWN} Contre ({len(down_ids)})", value=format_voters(down_ids), inline=True)


def add_tie_breaker_field(embed, validated):
    """Ligne spéciale : la voix décisive du BoT'avernier en cas d'égalité."""
    choice = f"{VOTE_UP} Pour" if validated else f"{VOTE_DOWN} Contre"
    embed.add_field(name="⚖️ Voix décisive", value=f"🤖 **BoT'avernier** a tranché : {choice}", inline=False)


def add_to_ledger(entry, votes_for, votes_against=None, tie_breaker=False):
    """Ajoute une proposition validée au grand livre (lecture et écriture d'un bloc).

    `votes_against` vaut None pour un vote "seuil" (pas de vote contre possible).
    `tie_breaker` indique que le BoT'avernier a départagé une égalité."""
    record = {
        "item": entry["item"],
        "amount": entry["amount"],
        "reason": entry["reason"],
        "added_by": entry["added_by"],
        "votes_for": list(votes_for),
    }
    if votes_against is not None:
        record["votes_against"] = list(votes_against)
    if tie_breaker:
        record["tie_breaker"] = True

    ledger = load_ledger()
    ledger.setdefault(str(entry["user_id"]), []).append(record)
    save_ledger(ledger)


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
        if self.amount >= RATIO_MIN_AMOUNT:
            entry.update(mode=MODE_RATIO, votes_up=[], votes_down=[])
            reactions = [VOTE_UP, VOTE_DOWN]
        else:
            entry.update(mode=MODE_THRESHOLD, votes=[], vote_emoji=ICONS.get(self.item, LEGACY_VOTE_EMOJI))
            reactions = [vote_emoji(entry)]

        embed = build_proposal_embed(
            "⏳ Proposition de Tournée",
            f"{pick('proposal_new', **message_values(entry))}\n\n{proposal_description(entry)}",
            discord.Color.orange(),
            entry,
        )
        embed.add_field(name=VOTE_FIELD_NAME, value=vote_field_value(entry, PROPOSAL_TIMEOUT), inline=False)
        embed.set_footer(text=f"ID: {proposal_id}")

        # Mention du rôle à prévenir, s'il est configuré et existe sur le serveur
        role = discord.utils.get(interaction.guild.roles, name=PROPOSAL_PING_ROLE) if PROPOSAL_PING_ROLE else None
        if PROPOSAL_PING_ROLE and role is None:
            log.warning("Rôle « %s » introuvable sur le serveur, pas de mention", PROPOSAL_PING_ROLE)

        if role:
            await interaction.response.send_message(
                content=f"{role.mention} Nouvelle proposition !",
                embed=embed,
                allowed_mentions=discord.AllowedMentions(roles=[role]),
            )
        else:
            await interaction.response.send_message(embed=embed)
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
            discord.SelectOption(
                label=f"×{i}",
                value=str(i),
                description="Vote à la majorité 👍 / 👎" if i >= RATIO_MIN_AMOUNT else None,
            )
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
        self.resume_task = asyncio.create_task(self.resume_pending_proposals())

    async def cog_unload(self):
        if self.resume_task:
            self.resume_task.cancel()
        for proposal_id in list(self.timers):
            self.stop_timers(proposal_id)
        for task in list(self.live_tasks):
            task.cancel()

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
        if is_ratio(entry):
            embed, verdict = await self.resolve_ratio_vote(entry, message)
        else:
            embed = build_proposal_embed(
                "❌ Tournée Annulée",
                pick("threshold_cancelled", **message_values(entry)),
                discord.Color.red(),
                entry,
            )
            embed.add_field(name="🗳️ Votants", value=format_voters(entry["votes"]), inline=False)
            embed.set_footer(text=f"Expiré avec {len(entry['votes'])}/{REQUIRED_VOTES} votes")

        if message is None:
            return
        try:
            await message.edit(embed=embed)
            await message.clear_reactions()
        except discord.HTTPException as e:
            log.warning("Impossible de mettre à jour la proposition expirée %s : %s", proposal_id, e)

        # Une modification de message ne notifie personne : on annonce le verdict en réponse.
        # La mention de la victime est hors de l'embed, sinon elle ne serait pas notifiée.
        if verdict:
            try:
                await message.reply(
                    content=f"🔔 <@{entry['user_id']}>, le verdict est tombé !",
                    embed=verdict,
                    mention_author=False,
                )
            except discord.HTTPException as e:
                log.warning("Impossible d'annoncer le résultat de %s : %s", proposal_id, e)

    async def resolve_ratio_vote(self, entry, message):
        """Décide d'un vote à la majorité. Retourne (embed de la proposition, embed du verdict)."""
        up_ids, down_ids = entry["votes_up"], entry["votes_down"]
        if message is not None:
            try:
                up_ids, down_ids = await self.count_ratio_votes(message)
            except discord.HTTPException as e:
                log.warning("Comptage des réactions impossible, utilisation des votes enregistrés : %s", e)
        up, down = len(up_ids), len(down_ids)
        tie = up == down

        values = message_values(entry)
        if tie:
            validated = random.choice([True, False])
            # 0 – 0 : personne n'a voté, phrases dédiées
            prefix = "empty" if up == 0 else "tie"
            description = pick(f"{prefix}_{'validated' if validated else 'rejected'}", **values)
            verdict_text = f"{description}\n\nProposition : {values['item']}"
        else:
            validated = up > down
            description = pick("majority_validated" if validated else "majority_rejected", **values)
            verdict_text = description

        if validated:
            add_to_ledger(entry, up_ids, down_ids, tie_breaker=tie)
            embed = build_proposal_embed("✅ Tournée Validée !", description, discord.Color.green(), entry)
        else:
            embed = build_proposal_embed("❌ Tournée Rejetée", description, discord.Color.red(), entry)

        score = f"{VOTE_UP} {up} – {VOTE_DOWN} {down}"
        add_ratio_voter_fields(embed, up_ids, down_ids)
        embed.set_footer(text=f"Résultat du vote : {score}")
        log.info("Vote à la majorité %s : %d-%d → %s", entry.get("message_id"), up, down,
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
        return embed, verdict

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
        reaction_to_remove = None  # Vote opposé à retirer (un seul camp par personne)

        # Toutes les modifications des fichiers sont faites d'un bloc, sans attente entre lecture et écriture
        if is_ratio(entry):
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

        if validated:
            del pending[proposal_id]
            add_to_ledger(entry, entry["votes"])
        save_pending(pending)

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
                embed.set_footer(text=f"Validé avec {len(entry['votes'])} votes")
                await message.edit(embed=embed)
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
            description=f"Proposer une tournée pour **{user.mention}**\n\nChoisis l'item et la quantité :",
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
            f"*×1 à ×{RATIO_MIN_AMOUNT - 1} : {REQUIRED_VOTES} vote(s) requis • "
            f"×{RATIO_MIN_AMOUNT} à ×{MAX_ADD_AMOUNT} : vote à la majorité*",
            discord.Color.orange(),
        )

        for entry in pending.values():
            user = guild.get_member(entry["user_id"]) or await self.bot.fetch_user(entry["user_id"])
            emoji = ICONS.get(entry["item"], "❓")
            time_left = format_duration(seconds_left(entry))

            if is_ratio(entry):
                votes = (
                    f"**Majorité :** {VOTE_UP} {len(entry['votes_up'])} • {VOTE_DOWN} {len(entry['votes_down'])}"
                    f" \u2009• \u2009⏰ Résultat dans {time_left}"
                )
            else:
                votes = (
                    f"**Votes :** {len(entry['votes'])}/{REQUIRED_VOTES} {vote_emoji(entry)}"
                    f" \u2009• \u2009⏰ {time_left}"
                )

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
