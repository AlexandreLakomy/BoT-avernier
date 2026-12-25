# dashboard_command.py

from datetime import datetime

import discord
from discord import app_commands
from discord.ext import commands

from credits import MAX_CREDITS, all_balances, credit_bar
from utils import ICONS, EmbedPaginator, load_ledger, send_paginated


def now_str():
    return datetime.now().strftime("%d/%m/%Y %H:%M")


MAX_VOTER_NAMES = 5  # Au-delà, on affiche "+N" pour garder les colonnes lisibles


def credit_line(n):
    return f"💳 Crédit : **{n}/{MAX_CREDITS}** {credit_bar(n)}"


def member_name(guild, user_id):
    member = guild.get_member(user_id)
    return member.display_name if member else "Inconnu"


def voter_names(guild, user_ids):
    if not user_ids:
        return "Personne"
    names = [member_name(guild, uid) for uid in user_ids[:MAX_VOTER_NAMES]]
    extra = len(user_ids) - MAX_VOTER_NAMES
    return ", ".join(names) + (f" +{extra}" if extra > 0 else "")


def entry_field(guild, entry):
    """Retourne (nom, valeur) du field affichant une entrée du grand livre."""
    emoji = ICONS.get(entry["item"], "❓")
    reason = entry.get("reason")
    name = f"{emoji} {entry['item']} × {entry['amount']}"
    value = (
        f"**Raison :** {'*' + reason + '*' if reason else 'Aucune'}\n"
        f"**Ajouté par :** {member_name(guild, entry['added_by'])}\n"
    )
    if entry.get("appeal"):  # Dette issue d'un appel
        appeal = entry["appeal"]
        result = "gagné" if appeal["won"] else "perdu"
        value += f"**⚔️ Appel {result} par :** {member_name(guild, appeal['appellant'])}\n"

    # Votants : absents des entrées validées avant l'enregistrement des votes
    if "votes_against" in entry:  # Vote à la majorité
        value += (
            f"**Pour 👍 :** {voter_names(guild, entry.get('votes_for', []))}\n"
            f"**Contre 👎 :** {voter_names(guild, entry['votes_against'])}\n"
        )
    elif "votes_for" in entry:
        value += f"**Votants :** {voter_names(guild, entry['votes_for'])}\n"

    # Égalité départagée par le bot (seules les tournées validées sont dans le grand livre)
    if entry.get("tie_breaker"):
        value += "**Voix décisive :** 🤖 BoT'avernier 👍\n"

    return name, value + "⠀"


class Dashboard(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="dashboard", description="Affiche le dashboard complet ou celui d'un utilisateur.")
    @app_commands.describe(user="Utilisateur dont vous souhaitez afficher les détails (optionnel)")
    @app_commands.guild_only()
    async def dashboard(self, interaction: discord.Interaction, user: discord.User | None = None):
        ledger = load_ledger()
        credits = all_balances()

        if not ledger and not credits:
            return await interaction.response.send_message("📭 Le grand livre est vide.", ephemeral=True)

        if user and str(user.id) not in ledger and not credits.get(user.id):
            return await interaction.response.send_message(
                f"🎉 {user.mention} n'a aucune tournée à payer, et pas de crédit.", ephemeral=True
            )

        await interaction.response.defer()
        guild = interaction.guild

        # =====================================================
        # 1️⃣ MODE INDIVIDUEL
        # =====================================================
        if user:
            entries = ledger.get(str(user.id), [])
            description = "" if entries else "🎉 **Aucune tournée à payer**"
            if credits.get(user.id):
                description += f"\n{credit_line(credits[user.id])}"
            pager = EmbedPaginator(f"⸻ ✦ {user.display_name} ✦ ⸻", description.strip(), discord.Color.blue())
            for entry in entries:
                name, value = entry_field(guild, entry)
                pager.add_field(name, value, inline=True)

            if user.avatar:
                for page in pager.pages:
                    page.set_thumbnail(url=user.avatar.url)

            return await send_paginated(interaction, pager.pages, f"Mis à jour le {now_str()}")

        # =====================================================
        # 2️⃣ MODE COMPLET
        # =====================================================
        pager = EmbedPaginator(
            "🧾 Grand Livre Détaillé",
            "Liste complète de toutes les entrées enregistrées.",
            discord.Color.blue(),
        )

        for user_id, entries in ledger.items():
            header = f"**⸻ ✦ <@{user_id}> ✦ ⸻**\n"
            if credits.get(int(user_id)):
                header += f"{credit_line(credits[int(user_id)])}\n"
            fields = [entry_field(guild, entry) for entry in entries]

            # On garde la section d'un utilisateur sur une seule page si possible
            section_size = len("⠀") + len(header) + sum(len(n) + len(v) for n, v in fields)
            if not pager.has_room(1 + len(fields), section_size):
                pager.new_page()
            pager.add_field("⠀", header, inline=False)

            for name, value in fields:
                # Section trop longue pour une page : on continue sur la suivante en rappelant l'utilisateur
                if not pager.has_room(1, len(name) + len(value)):
                    pager.new_page()
                    pager.add_field("⠀", f"**⸻ ✦ <@{user_id}> ✦ ⸻** *(suite)*\n", inline=False)
                pager.add_field(name, value, inline=True)

        # Personnes sans dette mais avec du crédit
        for user_id, n in credits.items():
            if str(user_id) in ledger:
                continue
            value = f"**⸻ ✦ <@{user_id}> ✦ ⸻**\n🎉 Aucune tournée à payer\n{credit_line(n)}\n"
            pager.add_field("⠀", value, inline=False)

        await send_paginated(interaction, pager.pages, f"Mis à jour le {now_str()}")

    @app_commands.command(name="dashboardsummary", description="Affiche un résumé consolidé des consommations")
    @app_commands.guild_only()
    async def dashboardsummary(self, interaction: discord.Interaction):
        ledger = load_ledger()

        if not ledger:
            embed = discord.Embed(
                title="📭 Aucune donnée",
                description="Personne n'a encore rien consommé.",
                color=discord.Color.greyple(),
            )
            return await interaction.response.send_message(embed=embed, ephemeral=True)

        await interaction.response.defer()

        # Calcul des totaux par utilisateur et global
        summary = {}
        grand_total = {}
        for user_id, entries in ledger.items():
            user_items = summary.setdefault(user_id, {})
            for entry in entries:
                item = entry["item"]
                user_items[item] = user_items.get(item, 0) + entry["amount"]
                grand_total[item] = grand_total.get(item, 0) + entry["amount"]

        pager = EmbedPaginator(
            "📊 Résumé Global",
            "Synthèse des consommations par utilisateur.",
            discord.Color.green(),
        )

        for user_id, items in summary.items():
            member = interaction.guild.get_member(int(user_id))
            username = member.mention if member else f"`Utilisateur inconnu ({user_id})`"
            header_text = f"**   ✦ {username} ✦ ⸻**"
            consommations_text = "\n".join(
                f"{ICONS.get(item, '❓')} **{item}** : `×{amount}`"
                for item, amount in sorted(items.items())
            )

            # Les 2 fields d'un utilisateur restent sur la même page
            section_size = len("⠀") + len(header_text) + len("Consommations") + len(consommations_text)
            if not pager.has_room(2, section_size):
                pager.new_page()
            pager.add_field("⠀", header_text, inline=False)
            pager.add_field("Consommations", consommations_text, inline=True)

        # Total général sur la dernière page
        separator = "**━━━━━━━━━━━━━━━━━━━**"
        total_text = " • ".join(f"{ICONS.get(i, '❓')} {a}" for i, a in sorted(grand_total.items()))
        if not pager.has_room(2, len("⠀") + len(separator) + len("📈 Total Général") + len(total_text)):
            pager.new_page()
        pager.add_field("⠀", separator, inline=False)
        pager.add_field("📈 Total Général", total_text, inline=False)

        await send_paginated(interaction, pager.pages, f"Généré le {now_str()}")


async def setup(bot):
    await bot.add_cog(Dashboard(bot))
