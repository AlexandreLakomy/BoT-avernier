# history_command.py
# /history : historique de toutes les propositions
# /leaderboard : le "Hall of Shame" de la taverne

import logging
from collections import Counter
from datetime import datetime

import discord
from discord import app_commands
from discord.ext import commands

from credits import (
    KIND_APPEAL,
    KIND_GIFT,
    KIND_PAID_AHEAD,
    KIND_RANDOM_GIFT,
    KIND_USED,
    MAX_CREDITS,
    balance,
    credit_log,
    gifted_stats,
)
from history import (
    STATE_APPEALED,
    STATE_CANCELLED,
    STATE_IN_PROGRESS,
    STATE_PAID,
    STATE_PARTIAL,
    STATE_REJECTED,
    STATE_VOTING,
    STATUS_VALIDATED,
    all_records,
    migrate_legacy_ledger,
    paid_amount,
    record_state,
)
from utils import (
    ICONS,
    EmbedPaginator,
    format_date,
    format_duration,
    load_history,
    load_ledger,
    load_pending,
    mention_list,
    send_paginated,
)

log = logging.getLogger(__name__)

HISTORY_PER_PAGE = 8       # Propositions affichées par page de /history
MAX_PAYMENTS_SHOWN = 3     # Paiements détaillés par proposition (les plus récents)
LEADERBOARD_SIZE = 5       # Nombre de personnes par classement
MEDALS = ["🥇", "🥈", "🥉", "4.", "5.", "6.", "7.", "8.", "9.", "10."]

STATE_LABELS = {
    STATE_VOTING: "🗳️ **En vote**",
    STATE_IN_PROGRESS: "⏳ **En cours** (non payée)",
    STATE_PARTIAL: "🟡 **Partiellement payée**",
    STATE_PAID: "✅ **Payée**",
    STATE_REJECTED: "❌ **Rejetée**",
    STATE_CANCELLED: "💨 **Annulée**",
    STATE_APPEALED: "⚔️ **Contestée** (remplacée par l'appel)",
}

STATE_CREDIT = "credit"  # Mouvement de crédit (journal de credits.json)

# Filtres de /history : valeur du choix -> états affichés
STATUS_FILTERS = {
    "in_progress": {STATE_IN_PROGRESS, STATE_PARTIAL},
    "paid": {STATE_PAID},
    "voting": {STATE_VOTING},
    "rejected": {STATE_REJECTED, STATE_CANCELLED, STATE_APPEALED},
    "credit": {STATE_CREDIT},
}

CREDIT_KIND_LABELS = {
    KIND_PAID_AHEAD: ("💳", "Paiement en avance"),
    KIND_GIFT: ("🎁", "Cadeau"),
    KIND_RANDOM_GIFT: ("🎲", "Cadeau au hasard"),
    KIND_USED: ("🛡️", "Crédit utilisé automatiquement"),
    KIND_APPEAL: ("⚔️", "Crédit gagné en appel"),
}

SEPARATOR = "─" * 28  # Ligne ajoutée sous chaque entrée de /history


def now_str():
    return datetime.now().strftime("%d/%m/%Y %H:%M")


def item_totals(counter):
    """Counter {item: quantité} -> "🍻 ×5 • ☕ ×2"."""
    parts = [f"{ICONS.get(item, '❓')} ×{qty}" for item, qty in sorted(counter.items()) if qty > 0]
    return " • ".join(parts) if parts else "rien"


def is_credit(record):
    return record.get("status") == STATE_CREDIT


def state_of(record):
    return STATE_CREDIT if is_credit(record) else record_state(record)


def concerns(record, user_id):
    """La ligne d'historique concerne-t-elle cette personne ?"""
    if is_credit(record):
        return user_id in (record["from"], record["to"])
    return record["user_id"] == user_id


def history_with_credits():
    """Propositions + mouvements de crédit, du plus récent au plus ancien."""
    records = all_records()
    for event in credit_log():
        records.append({**event, "status": STATE_CREDIT, "proposed_at": event["at"]})
    records.sort(key=lambda r: r.get("proposed_at") or "", reverse=True)
    return records


def summary_line(records):
    proposals = [r for r in records if not is_credit(r)]
    states = Counter(record_state(r) for r in proposals)
    credits_count = len(records) - len(proposals)
    return (
        f"📊 **{len(proposals)}** proposition(s) • "
        f"✅ {states[STATE_PAID]} payée(s) • "
        f"⏳ {states[STATE_IN_PROGRESS] + states[STATE_PARTIAL]} en cours • "
        f"🗳️ {states[STATE_VOTING]} en vote • "
        f"❌ {states[STATE_REJECTED] + states[STATE_CANCELLED] + states[STATE_APPEALED]} rejetée(s) / annulée(s) • "
        f"💳 {credits_count} mouvement(s) de crédit"
    )


def credit_field(guild, event):
    """Retourne (nom, valeur) du field affichant un mouvement de crédit."""
    emoji, label = CREDIT_KIND_LABELS.get(event["kind"], ("💳", "Crédit"))

    def name_of(user_id):
        member = guild.get_member(user_id)
        return member.display_name if member else "Inconnu"

    if event["from"] == event["to"]:
        name = f"{emoji} {label} — {name_of(event['to'])}"
    else:
        name = f"{emoji} {label} — {name_of(event['from'])} → {name_of(event['to'])}"

    lines = [f"💳 **Crédit** • 📅 {format_date(event['at'])}"]
    if event["from"] != event["to"]:
        lines.append(f"<@{event['from']}> → <@{event['to']}>")
    if event.get("acquitted"):
        lines.append(f"✅ Dette réglée : {item_totals(Counter(event['acquitted']))}")
    if event.get("credited"):
        lines.append(f"➕ {event['credited']} crédit(s) ajouté(s)")
    return name, "\n".join(lines)


def record_field(guild, record):
    """Retourne (nom, valeur) du field affichant une proposition de l'historique."""
    if is_credit(record):
        return credit_field(guild, record)
    emoji = ICONS.get(record["item"], "❓")
    target = guild.get_member(record["user_id"])
    target_name = target.display_name if target else "Inconnu"
    name = f"{emoji} {record['item']} ×{record['amount']} → {target_name}"

    state = record_state(record)
    status = STATE_LABELS[state]
    if state == STATE_PARTIAL:
        status += f" ({paid_amount(record)}/{record['amount']})"
    elif state == STATE_VOTING and record.get("expires_at"):
        seconds = (datetime.fromisoformat(record["expires_at"]) - datetime.now()).total_seconds()
        status += f" • ⏰ {format_duration(seconds)}"

    lines = [status]
    if record.get("legacy"):
        lines.append(f"📅 Date inconnue (avant l'historique) • par <@{record['added_by']}>")
    else:
        lines.append(f"📅 {format_date(record['proposed_at'])} • par <@{record['added_by']}>")

    if record.get("reason"):
        lines.append(f"💬 *{record['reason']}*")
    if record.get("withdrawn"):
        lines.append(f"🚫 Annulée par son auteur, <@{record['added_by']}>")
    if record.get("appeal"):
        appeal = record["appeal"]
        result = "en cours" if appeal["won"] is None else ("gagné" if appeal["won"] else "perdu")
        lines.append(f"⚔️ Appel {result} de <@{appeal['appellant']}> contre <@{appeal['respondent']}>")
    if record.get("jurors"):
        lines.append(f"👨‍⚖️ Jury : {mention_list(record['jurors'])}")

    # Votants
    if "votes_against" in record:
        lines.append(
            f"🗳️ 👍 {mention_list(record.get('votes_for', []))} • 👎 {mention_list(record['votes_against'])}"
        )
    elif record.get("votes_for"):
        lines.append(f"🗳️ {mention_list(record['votes_for'])}")
    if record.get("tie_breaker"):
        choice = "👍" if record["status"] == STATUS_VALIDATED else "👎"
        lines.append(f"⚖️ Voix décisive : 🤖 BoT'avernier {choice}")

    # Paiements (les plus récents)
    payments = record.get("payments", [])
    for payment in payments[-MAX_PAYMENTS_SHOWN:]:
        line = f"💸 ×{payment['amount']} acquitté le {format_date(payment['at'])} par <@{payment['by']}>"
        if payment.get("comment"):
            line += f" — *{payment['comment']}*"
        lines.append(line)
    if len(payments) > MAX_PAYMENTS_SHOWN:
        lines.append(f"*… et {len(payments) - MAX_PAYMENTS_SHOWN} paiement(s) plus ancien(s)*")

    return name, "\n".join(lines)


def ranking(counter, unit=""):
    """Top du classement sous forme de lignes avec médailles."""
    top = [(uid, n) for uid, n in counter.most_common(LEADERBOARD_SIZE) if n > 0]
    if not top:
        return "*Personne pour l'instant*"
    return "\n".join(f"{MEDALS[i]} <@{uid}> — **{n}**{unit}" for i, (uid, n) in enumerate(top))


class HistoryCommand(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        imported = migrate_legacy_ledger()
        if imported:
            log.info("%d dette(s) du grand livre importée(s) dans l'historique", imported)

    # ---------------------------------------------------------
    # /history
    # ---------------------------------------------------------
    @app_commands.command(name="history", description="Historique de toutes les propositions de tournées")
    @app_commands.describe(
        user="Afficher uniquement ce qui concerne cette personne",
        status="Filtrer par statut",
    )
    @app_commands.choices(status=[
        app_commands.Choice(name="⏳ En cours (non payées)", value="in_progress"),
        app_commands.Choice(name="✅ Payées", value="paid"),
        app_commands.Choice(name="🗳️ En vote", value="voting"),
        app_commands.Choice(name="❌ Rejetées / annulées", value="rejected"),
        app_commands.Choice(name="💳 Mouvements de crédit", value="credit"),
    ])
    @app_commands.guild_only()
    async def history(
        self,
        interaction: discord.Interaction,
        user: discord.User | None = None,
        status: app_commands.Choice[str] | None = None,
    ):
        records = history_with_credits()
        if user:
            records = [r for r in records if concerns(r, user.id)]

        # Résumé (sur tout ce qui concerne la personne, avant le filtre de statut)
        if user:
            owed, paid = Counter(), Counter()
            for r in records:
                if r["status"] == STATUS_VALIDATED and r["user_id"] == user.id:
                    owed[r["item"]] += r["amount"] - paid_amount(r)
                    paid[r["item"]] += paid_amount(r)
            description = (
                f"📂 **Casier de {user.mention}**\n"
                f"{summary_line(records)}\n"
                f"🍻 Reste à payer : {item_totals(owed)} • 💸 Déjà payé : {item_totals(paid)}\n"
                f"💳 Crédit : {balance(user.id)}/{MAX_CREDITS}"
            )
        else:
            description = summary_line(records)

        if status:
            description += f"\n🔎 Filtre : {status.name}"
            records = [r for r in records if state_of(r) in STATUS_FILTERS[status.value]]

        if not records:
            return await interaction.response.send_message(
                "📭 Rien ne correspond à cette recherche.", ephemeral=True
            )

        await interaction.response.defer()

        pager = EmbedPaginator(
            "📜 Historique de la Taverne",
            description,
            discord.Color.dark_gold(),
            max_fields=HISTORY_PER_PAGE,
        )
        for record in records:
            name, value = record_field(interaction.guild, record)
            if len(value) + len(SEPARATOR) + 1 <= 1024:  # Limite Discord d'un champ
                value += "\n" + SEPARATOR
            pager.add_field(name, value, inline=False)

        await send_paginated(interaction, pager.pages, f"Du plus récent au plus ancien • {now_str()}")

    # ---------------------------------------------------------
    # /leaderboard
    # ---------------------------------------------------------
    @app_commands.command(name="leaderboard", description="Le Hall of Shame de la taverne")
    @app_commands.guild_only()
    async def leaderboard(self, interaction: discord.Interaction):
        history = list(load_history().values())
        ledger = load_ledger()
        pending = load_pending()

        if not history and not ledger and not pending:
            return await interaction.response.send_message("📭 La taverne est encore vide.", ephemeral=True)

        # Dettes en cours (grand livre)
        in_debt = Counter()
        for user_id, entries in ledger.items():
            in_debt[int(user_id)] += sum(e["amount"] for e in entries)

        condemned, paid, accusers, voters = Counter(), Counter(), Counter(), Counter()
        ties = Counter()
        for r in history:
            accusers[r["added_by"]] += 1
            for uid in r.get("votes_for", []) + r.get("votes_against", []):
                voters[uid] += 1
            if r["status"] == STATUS_VALIDATED:
                condemned[r["user_id"]] += r["amount"]
                paid[r["user_id"]] += paid_amount(r)
            if r.get("tie_breaker"):
                ties["validated" if r["status"] == STATUS_VALIDATED else "rejected"] += 1
        for entry in pending.values():
            accusers[entry["added_by"]] += 1

        embed = discord.Embed(
            title="🏆 Hall of Shame de la Taverne",
            description="Les légendes (et les fauchés) de la taverne.",
            color=discord.Color.gold(),
        )
        embed.add_field(name="🍻 Les plus endettés (à payer)", value=ranking(in_debt), inline=True)
        embed.add_field(name="⚖️ Les plus condamnés (total)", value=ranking(condemned), inline=True)
        embed.add_field(name="\u200b", value="\u200b", inline=False)
        embed.add_field(name="💸 Les meilleurs payeurs", value=ranking(paid), inline=True)
        embed.add_field(name="⚔️ Les plus gros accusateurs", value=ranking(accusers, " proposition(s)"), inline=True)
        embed.add_field(name="\u200b", value="\u200b", inline=False)
        embed.add_field(name="🗳️ Les votants les plus actifs", value=ranking(voters, " vote(s)"), inline=True)
        total_ties = ties["validated"] + ties["rejected"]
        embed.add_field(
            name="🤖 Le BoT'avernier a tranché",
            value=(
                f"**{total_ties}** égalité(s)\n👍 {ties['validated']} validée(s) • 👎 {ties['rejected']} rejetée(s)"
                if total_ties else "*Jamais… pour l'instant* 😈"
            ),
            inline=True,
        )
        embed.add_field(name="\u200b", value="\u200b", inline=False)
        embed.add_field(name="🎁 Les plus généreux", value=ranking(gifted_stats(), " tournée(s) offerte(s)"), inline=True)
        embed.set_footer(text=f"Généré le {now_str()}")
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(HistoryCommand(bot))
