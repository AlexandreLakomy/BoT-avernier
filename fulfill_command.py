# fulfill_command.py

from datetime import datetime

import discord
from discord import app_commands
from discord.ext import commands

from history import record_payments
from messages import pick
from utils import ICONS, load_ledger, save_ledger

QUICK_AMOUNTS = 5        # Quantités proposées directement dans le menu (×1 à ×5)
MAX_FULFILL_AMOUNT = 99  # Quantité maximale acquittable en une fois
OTHER_VALUE = "other"    # Valeur de l'option "Autre…" du menu


# ============================================================
# MODAL : Quantité libre ("Autre…")
# ============================================================

class AmountModal(discord.ui.Modal, title="Quantité à acquitter"):
    """Saisie libre de la quantité, ramenée à la dette de la personne si elle la dépasse."""

    def __init__(self, fulfill_view):
        super().__init__()
        self.fulfill_view = fulfill_view
        max_amount = fulfill_view.max_amount()
        current = fulfill_view.amount

        self.text_input = discord.ui.TextInput(
            placeholder=f"Maximum : {max_amount}",
            # Pré-rempli avec la quantité déjà saisie, pour pouvoir la modifier
            default=str(current) if current and current > QUICK_AMOUNTS else None,
            min_length=1,
            max_length=len(str(max_amount)),
        )
        self.add_item(discord.ui.Label(text=f"Quantité (1 à {max_amount})", component=self.text_input))

    async def on_submit(self, interaction: discord.Interaction):
        view = self.fulfill_view
        max_amount = view.max_amount()

        text = self.text_input.value.strip()
        if not (text.isascii() and text.isdigit()) or int(text) < 1:
            return await interaction.response.send_message(
                f"⚠️ Entre un nombre entier entre 1 et {max_amount}.", ephemeral=True
            )

        # Une valeur trop grande est ramenée au maximum
        view.amount = min(int(text), max_amount)
        view.build_components()
        await interaction.response.edit_message(view=view)


# ============================================================
# MODAL : Commentaire
# ============================================================

class FulfillModal(discord.ui.Modal, title="Ajouter un commentaire"):

    comment = discord.ui.TextInput(
        label="Commentaire (optionnel)",
        placeholder="Ex : payé au bar",
        max_length=100,
        required=False,
    )

    def __init__(self, user_id, item, amount):
        super().__init__()
        self.user_id = user_id
        self.item = item
        self.amount = amount

    async def on_submit(self, interaction: discord.Interaction):
        # Le grand livre est relu ici : il a pu changer depuis l'ouverture de la commande
        ledger = load_ledger()

        uid = str(self.user_id)
        remaining = self.amount
        payments = []  # (history_id, quantité) pour l'historique

        # Décrémentation des dettes existantes (les plus anciennes d'abord)
        for entry in ledger.get(uid, []):
            if remaining <= 0:
                break
            if entry["item"] != self.item:
                continue

            taken = min(entry["amount"], remaining)
            entry["amount"] -= taken
            remaining -= taken
            if taken and entry.get("history_id"):
                payments.append((entry["history_id"], taken))

        removed = self.amount - remaining

        if removed == 0:
            return await interaction.response.edit_message(
                content=f"⚠️ Plus aucune dette **{self.item}** pour <@{self.user_id}> : "
                        "elle a déjà été acquittée entre-temps. Rien n'a été modifié.",
                embed=None,
                view=None,
            )

        # Suppression des entrées soldées, puis de l'utilisateur s'il n'a plus aucune dette
        ledger[uid] = [e for e in ledger[uid] if e["amount"] > 0]
        if not ledger[uid]:
            del ledger[uid]

        save_ledger(ledger)
        record_payments(payments, interaction.user.id, self.comment.value)

        # Créer un embed pour l'acquittement
        embed = discord.Embed(
            title="✅ Tournée Acquittée !",
            description=pick(
                "fulfilled",
                victim=f"<@{self.user_id}>",
                payer=f"<@{interaction.user.id}>",
                item=f"{ICONS.get(self.item, '❓')} **{self.item} ×{removed}**",
            ),
            color=discord.Color.green(),
        )
        embed.add_field(name="🙋 Victime", value=f"<@{self.user_id}>", inline=True)
        embed.add_field(name=f"{ICONS.get(self.item, '❓')} Item", value=f"{self.item} ×{removed}", inline=True)
        embed.add_field(name="✅ Acquitté par", value=f"<@{interaction.user.id}>", inline=True)

        if self.comment.value:
            embed.add_field(name="💬 Commentaire", value=self.comment.value, inline=False)

        embed.set_footer(text=f"Payé le {datetime.now().strftime('%d/%m/%Y à %H:%M')}")

        # Fermer le message éphémère
        confirmation = "✅ Acquittement enregistré et publié !"
        if removed < self.amount:
            confirmation += f"\n⚠️ Seulement ×{removed} restai(en)t à acquitter (au lieu de ×{self.amount})."
        await interaction.response.edit_message(content=confirmation, embed=None, view=None)

        # Envoyer un message public dans le canal
        await interaction.channel.send(embed=embed)

# ============================================================
# VIEW : Sélection item + quantité
# ============================================================

class FulfillView(discord.ui.View):

    def __init__(self, user, items_due):
        super().__init__(timeout=120)

        self.user = user
        self.items_due = items_due
        self.item = None
        self.amount = None
        self.item_select = None
        self.amount_select = None

        self.build_components()

    def max_amount(self):
        """Quantité maximale acquittable pour l'item choisi (dette restante, plafonnée à 99)."""
        return min(self.items_due.get(self.item, 0), MAX_FULFILL_AMOUNT)

    def build_components(self):
        """(Re)crée les deux menus en conservant les valeurs déjà choisies."""
        if self.item_select:
            self.remove_item(self.item_select)
        if self.amount_select:
            self.remove_item(self.amount_select)

        # -------- SELECT ITEM --------
        self.item_select = discord.ui.Select(
            placeholder="Choisir l'item à acquitter",
            options=[
                discord.SelectOption(
                    label=f"{item} (×{total} restant)",
                    emoji=ICONS.get(item, "❓"),
                    value=item,
                    default=(item == self.item),
                )
                for item, total in self.items_due.items()
            ],
            row=0,
        )
        self.item_select.callback = self.on_item_select
        self.add_item(self.item_select)

        # -------- SELECT AMOUNT (désactivé tant qu'aucun item n'est choisi) --------
        # ×1 à ×5 (sans dépasser la dette), plus "Autre…" si la dette dépasse 5
        max_amount = self.max_amount() if self.item else QUICK_AMOUNTS
        options = [
            discord.SelectOption(label=f"×{i}", value=str(i), default=(i == self.amount))
            for i in range(1, min(max_amount, QUICK_AMOUNTS) + 1)
        ]
        if max_amount > QUICK_AMOUNTS:
            # "Autre…" n'est jamais marqué comme sélectionné : sinon Discord n'envoie rien
            # quand on le rechoisit, et on ne pourrait plus modifier la quantité saisie.
            options.append(discord.SelectOption(
                label="Autre…",
                description=f"Saisir une quantité jusqu'à {max_amount}",
                emoji="✏️",
                value=OTHER_VALUE,
            ))

        # Quantité saisie via "Autre…" : affichée dans le texte du menu
        custom = self.amount is not None and self.amount > QUICK_AMOUNTS
        self.amount_select = discord.ui.Select(
            placeholder=f"✏️ Autre : ×{self.amount}" if custom else "Choisir la quantité",
            options=options,
            row=1,
            disabled=self.item is None,
        )
        self.amount_select.callback = self.on_amount_select
        self.add_item(self.amount_select)

    async def on_item_select(self, interaction: discord.Interaction):
        self.item = self.item_select.values[0]
        self.amount = None  # La quantité possible dépend de l'item
        self.build_components()
        await interaction.response.edit_message(view=self)

    async def on_amount_select(self, interaction: discord.Interaction):
        value = self.amount_select.values[0]
        if value == OTHER_VALUE:
            return await interaction.response.send_modal(AmountModal(self))

        self.amount = int(value)
        self.build_components()
        await interaction.response.edit_message(view=self)

    @discord.ui.button(
        label="Acquitter",
        style=discord.ButtonStyle.green,
        emoji="✅",
        row=2,
    )
    async def confirm(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        if not self.item or not self.amount:
            return await interaction.response.send_message(
                "⚠️ Sélectionne l'item et la quantité.",
                ephemeral=True,
            )

        await interaction.response.send_modal(
            FulfillModal(self.user.id, self.item, self.amount)
        )

# ============================================================
# COMMAND
# ============================================================

class FulfillCommand(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(
        name="fulfill",
        description="Acquitter une ou plusieurs tournées",
    )
    @app_commands.describe(
        user="La personne dont on acquitte la tournée",
    )
    @app_commands.guild_only()
    async def fulfill(
        self,
        interaction: discord.Interaction,
        user: discord.User,
    ):
        ledger = load_ledger()
        uid = str(user.id)

        if not ledger.get(uid):
            return await interaction.response.send_message(
                f"🎉 {user.mention} n'a aucune tournée à acquitter.",
                ephemeral=True,
            )

        items_due = {}
        for entry in ledger[uid]:
            item = entry["item"]
            items_due[item] = items_due.get(item, 0) + entry["amount"]

        embed = discord.Embed(
            title="💸 Acquitter une tournée",
            description=f"Choisis l'item et la quantité à acquitter pour {user.mention}",
            color=discord.Color.green(),
        )

        await interaction.response.send_message(
            embed=embed,
            view=FulfillView(user, items_due),
            ephemeral=True,
        )

# ============================================================
# SETUP
# ============================================================

async def setup(bot):
    await bot.add_cog(FulfillCommand(bot))
