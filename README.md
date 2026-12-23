# BoT-avernier
Bot discord BoT'avernier pour créer des tournées automatiquement

## Installation

Prérequis : Python 3.10 ou plus récent.

```bash
pip install -r requirements.txt
```

Créer un fichier `.env` à la racine contenant le token du bot :

```
DISCORD_TOKEN=ton_token_ici
```

Le bot a besoin de l'intent privilégié **Server Members** (à activer dans le portail développeur Discord) et de la permission **Gérer les messages** pour retirer les réactions des propositions terminées.

## Configuration

Les réglages se trouvent en haut de `add_command.py` :

| Constante | Rôle |
|---|---|
| `REQUIRED_VOTES` | Votes nécessaires pour valider une proposition de ×1 à ×3 |
| `PROPOSAL_TIMEOUT` | Durée d'une proposition, en secondes (36000 = 10 h) |
| `PROPOSAL_PING_ROLE` | Nom exact du rôle à mentionner à chaque nouvelle proposition (`None` pour désactiver). Le rôle doit être mentionnable, ou le bot doit avoir la permission « Mentionner @everyone, @here et tous les rôles ». |

## Lancement

```bash
python bot.py
```

## Commandes

| Commande | Description |
|---|---|
| `/add @user` | Propose une tournée (ou autre item, ×1 à ×5) due par quelqu'un. De ×1 à ×3, la proposition est validée dès qu'elle reçoit assez de réactions avec l'emoji de l'item (☕, 🍻…), sinon elle expire au bout de 10 h. De ×4 à ×5, c'est un vote à la majorité 👍 / 👎 dépouillé au bout de 10 h (en cas d'égalité, le bot tranche au hasard). |
| `/dashboardpending` | Liste les propositions en attente de validation. |
| `/dashboard [@user]` | Affiche le grand livre complet, ou les dettes d'une personne. |
| `/dashboardsummary` | Affiche les totaux par personne et le total général. |
| `/fulfill @user` | Acquitte une ou plusieurs dettes d'une personne. |

## Données

- `ledger.json` : les dettes validées, par identifiant Discord.
- `pending.json` : les propositions en cours de vote.
