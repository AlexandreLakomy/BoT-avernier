# credit_command.py
# /credit pay     : déclarer avoir payé une ou plusieurs tournées en avance (IRL)
# /credit give    : offrir ses crédits à quelqu'un (choisi ou au hasard parmi ceux qui doivent)
# /credit balance : voir les crédits

import random
from collections import Counter

import discord
from discord import app_commands
from discord.ext import commands

from credits import (
    KIND_GIFT,
    KIND_PAID_AHEAD,
    KIND_RANDOM_GIFT,
    MAX_CREDITS,
    all_balances,
    balance,
    bump_stat,
    credit_bar,
    debtors,
    deliver,
    log_event,
    take_credits,
)
from messages import pick
from utils import item_totals_text

MAX_UNITS_PER_COMMAND = 5


# ============================================================
# 🔵 HELPERS
# ============================================================
def delivery_lines(target_id, acquitted, credited):
    """Lignes décrivant ce qu'a reçu une personne."""
    lines = []
    if acquitted:
        lines.append(f"✅ Dette de <@{target_id}> réglée : {item_totals_text(acquitted)}")
    if credited:
        lines.append(f"💳 <@{target_id}> reçoit **{credited}** crédit(s) ({balance(target_id)}/{MAX_CREDITS})")
    return lines


def announce_embed(title, description, lines, color=discord.Color.teal()):
    embed = discord.Embed(title=title, description=description, color=color)
    if lines:
        embed.add_field(name="📋 Détail", value="\n".join(lines), inline=False)
    return embed


def give_randomly(payer_id, units, comment):
    """Offre `units` unités, chacune à une personne tirée au sort parmi celles qui doivent.

    Retourne ({target_id: Counter réglé}, unités non données faute de débiteurs)."""
    results = {}
    for _ in range(units):
        candidates = debtors(exclude=payer_id)
        if not candidates:
            break
        target = random.choice(candidates)
        acquitted, _, _ = deliver(target, payer_id, 1, comment)
        results.setdefault(target, Counter()).update(acquitted)
        units -= 1
    for target, acquitted in results.items():
        log_event(KIND_RANDOM_GIFT, payer_id, target, acquitted)
    return results, units


# ============================================================
# 🔵 VIEW : crédit plein, il faut offrir
# ============================================================
class OverflowView(discord.ui.View):
    """Le payeur a déjà le maximum de crédits : il doit offrir ce qu'il vient de payer."""

    def __init__(self, payer, units):
        super().__init__(timeout=300)
        self.payer = payer
        self.units = units

    async def interaction_check(self, interaction):
        if interaction.user.id != self.payer.id:
            await interaction.response.send_message("❌ Ce choix ne te concerne pas.", ephemeral=True)
            return False
        return True

    def prompt(self):
        return (
            f"💳 Tu as déjà **{MAX_CREDITS}/{MAX_CREDITS}** crédits ! Tu dois offrir "
            f"**{self.units}** tournée(s) payée(s) : choisis un membre, ou laisse le hasard décider "
            "parmi ceux qui doivent des tournées.\n*Rien n'est enregistré tant que tu n'as pas choisi.*"
        )

    async def finish(self, interaction, embed):
        """Met à jour le message éphémère, puis publie l'annonce dans le salon."""
        if self.units > 0:
            await interaction.response.edit_message(content=self.prompt(), view=self)
        else:
            self.stop()
            await interaction.response.edit_message(content="✅ C'est offert, merci pour eux !", view=None)
        await interaction.channel.send(embed=embed)

    @discord.ui.select(cls=discord.ui.UserSelect, placeholder="🎁 Offrir à un membre…")
    async def pick_member(self, interaction: discord.Interaction, select: discord.ui.UserSelect):
        target = select.values[0]
        if target.bot or target.id == self.payer.id:
            return await interaction.response.send_message(
                "❌ Choisis un autre membre (ni toi-même, ni un bot).", ephemeral=True
            )

        acquitted, credited, left = deliver(target.id, self.payer.id, self.units, "🎁 Offerte")
        given = self.units - left
        if given == 0:
            return await interaction.response.send_message(
                f"❌ {target.mention} ne doit rien et a déjà {MAX_CREDITS} crédits. Choisis quelqu'un d'autre !",
                ephemeral=True,
            )
        bump_stat("gifted", self.payer.id, given)
        log_event(KIND_GIFT, self.payer.id, target.id, acquitted, credited)
        self.units = left

        embed = announce_embed(
            "🎁 Cadeau !",
            pick("credit_gift", payer=self.payer.mention, target=target.mention),
            delivery_lines(target.id, acquitted, credited),
        )
        await self.finish(interaction, embed)

    @discord.ui.button(label="Au hasard parmi ceux qui doivent", emoji="🎲", style=discord.ButtonStyle.primary)
    async def pick_random(self, interaction: discord.Interaction, button: discord.ui.Button):
        results, left = give_randomly(self.payer.id, self.units, "🎲 Offerte au hasard")
        if not results:
            return await interaction.response.send_message(
                "🤷 Personne ne doit de tournée en ce moment ! Choisis un membre dans la liste.", ephemeral=True
            )
        bump_stat("gifted", self.payer.id, self.units - left)
        self.units = left

        lines = [line for target, acq in results.items() for line in delivery_lines(target, acq, 0)]
        first_target = f"<@{next(iter(results))}>"
        embed = announce_embed(
            "🎲 Le hasard a frappé !",
            pick("credit_random", payer=self.payer.mention, target=first_target),
            lines,
        )
        await self.finish(interaction, embed)


# ============================================================
# 🔵 COMMANDES
# ============================================================
@app_commands.guild_only()
class CreditCommand(commands.GroupCog, group_name="credit", group_description="Tournées payées en avance"):
    def __init__(self, bot):
        self.bot = bot
        super().__init__()

    @app_commands.command(name="pay", description="J'ai payé une ou plusieurs tournées en avance (IRL)")
    @app_commands.describe(quantity="Nombre de tournées payées (1 par défaut)")
    async def pay(
        self,
        interaction: discord.Interaction,
        quantity: app_commands.Range[int, 1, MAX_UNITS_PER_COMMAND] = 1,
    ):
        payer = interaction.user
        # D'abord ses propres dettes (les plus anciennes), puis du crédit jusqu'au maximum
        acquitted, credited, left = deliver(payer.id, payer.id, quantity, "💸 Payée IRL")
        bump_stat("paid_ahead", payer.id, credited)
        log_event(KIND_PAID_AHEAD, payer.id, payer.id, acquitted, credited)

        if acquitted or credited:
            if credited:
                description = pick("credit_added", payer=payer.mention)
            else:
                description = pick("fulfilled", victim=payer.mention, payer=payer.mention,
                                   item=item_totals_text(acquitted))
            embed = announce_embed("💳 Paiement en avance", description, delivery_lines(payer.id, acquitted, credited))
            await interaction.response.send_message(embed=embed)

        # Crédit plein : le reste doit être offert
        if left:
            view = OverflowView(payer, left)
            if interaction.response.is_done():
                await interaction.followup.send(view.prompt(), view=view, ephemeral=True)
            else:
                await interaction.response.send_message(view.prompt(), view=view, ephemeral=True)

    @app_commands.command(name="give", description="Offrir ses crédits à quelqu'un (ou au hasard parmi ceux qui doivent)")
    @app_commands.describe(
        user="La personne à qui offrir (vide = au hasard parmi ceux qui doivent des tournées)",
        quantity="Nombre de crédits à offrir (1 par défaut)",
    )
    async def give(
        self,
        interaction: discord.Interaction,
        user: discord.User | None = None,
        quantity: app_commands.Range[int, 1, MAX_UNITS_PER_COMMAND] = 1,
    ):
        giver = interaction.user
        available = balance(giver.id)
        if available < quantity:
            return await interaction.response.send_message(
                f"❌ Tu n'as que **{available}** crédit(s). Utilise `/credit pay` après avoir payé une tournée.",
                ephemeral=True,
            )

        if user:
            if user.bot or user.id == giver.id:
                return await interaction.response.send_message(
                    "❌ Choisis un autre membre (ni toi-même, ni un bot).", ephemeral=True
                )
            acquitted, credited, left = deliver(user.id, giver.id, quantity, "🎁 Offerte")
            given = quantity - left
            if given == 0:
                return await interaction.response.send_message(
                    f"❌ {user.mention} ne doit rien et a déjà {MAX_CREDITS} crédits.", ephemeral=True
                )
            take_credits(giver.id, given)
            bump_stat("gifted", giver.id, given)
            log_event(KIND_GIFT, giver.id, user.id, acquitted, credited)
            lines = delivery_lines(user.id, acquitted, credited)
            if left:
                lines.append(f"↩️ {left} crédit(s) non offert(s) : {user.mention} a atteint le maximum.")
            embed = announce_embed(
                "🎁 Cadeau !", pick("credit_gift", payer=giver.mention, target=user.mention), lines
            )
        else:
            results, left = give_randomly(giver.id, quantity, "🎲 Offerte au hasard")
            if not results:
                return await interaction.response.send_message(
                    "🤷 Personne ne doit de tournée en ce moment ! Garde ton crédit ou choisis un membre.",
                    ephemeral=True,
                )
            take_credits(giver.id, quantity - left)
            bump_stat("gifted", giver.id, quantity - left)
            lines = [line for target, acq in results.items() for line in delivery_lines(target, acq, 0)]
            embed = announce_embed(
                "🎲 Le hasard a frappé !",
                pick("credit_random", payer=giver.mention, target=f"<@{next(iter(results))}>"),
                lines,
            )

        embed.set_footer(text=f"Crédit restant de {giver.display_name} : {balance(giver.id)}/{MAX_CREDITS}")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="balance", description="Voir les crédits (les tiens, ceux d'un membre, ou de tout le monde)")
    @app_commands.describe(user="Le membre à consulter (vide = tout le monde)")
    async def balance_command(self, interaction: discord.Interaction, user: discord.User | None = None):
        if user:
            n = balance(user.id)
            embed = discord.Embed(
                title="💳 Crédits",
                description=f"{user.mention} a **{n}/{MAX_CREDITS}** crédit(s)\n{credit_bar(n)}",
                color=discord.Color.teal(),
            )
            return await interaction.response.send_message(embed=embed)

        balances = all_balances()
        if not balances:
            return await interaction.response.send_message(
                "💳 Personne n'a de crédit pour l'instant. Payez des tournées ! 🍻", ephemeral=True
            )
        lines = [
            f"<@{uid}> — **{n}/{MAX_CREDITS}** {credit_bar(n)}"
            for uid, n in balances.items()
        ]
        embed = discord.Embed(title="💳 Crédits de la taverne", description="\n".join(lines), color=discord.Color.teal())
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(CreditCommand(bot))
