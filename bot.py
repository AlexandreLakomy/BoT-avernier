# bot.py

import asyncio
import logging
import os

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

EXTENSIONS = ("add_command", "dashboard_command", "fulfill_command", "history_command", "credit_command")

log = logging.getLogger("bot")


class BoTavernier(commands.Bot):
    async def setup_hook(self):
        # Exécuté une seule fois au démarrage (contrairement à on_ready, rappelé à chaque reconnexion)
        for extension in EXTENSIONS:
            await self.load_extension(extension)
        synced = await self.tree.sync()
        log.info("Slash commands synchronisées : %d", len(synced))


intents = discord.Intents.default()
intents.guilds = True
intents.members = True

bot = BoTavernier(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
    log.info("Bot connecté comme : %s", bot.user)


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    """Gestion centralisée des erreurs des slash commands."""
    if isinstance(error, app_commands.NoPrivateMessage):
        message = "❌ Cette commande n'est utilisable que sur un serveur."
    else:
        command = interaction.command.name if interaction.command else "?"
        log.error("Erreur dans /%s", command, exc_info=error)
        cause = getattr(error, "original", error)
        message = f"❌ Erreur : {cause}"

    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
        log.warning("Impossible d'envoyer le message d'erreur à l'utilisateur")


async def main():
    discord.utils.setup_logging()
    if not TOKEN:
        raise SystemExit("DISCORD_TOKEN est absent du fichier .env")
    async with bot:
        await bot.start(TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
