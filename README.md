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
| `REQUIRED_VOTES` | Votes nécessaires pour valider une proposition en vote avec le logo |
| `PROPOSAL_TIMEOUT` | Durée d'une proposition, en secondes (36000 = 10 h) |
| `VOTE_MODES` | Modes de vote tirés au sort : `threshold` (logo), `ratio` (majorité), `jury` |
| `JURY_SIZE` / `JURY_ACTIVITY_DAYS` | Nombre de jurés, et nombre de jours dans lesquels un juré doit avoir écrit un message |
| `APPEAL_MULTIPLIER` / `APPEAL_CREDIT` | Multiplicateur de la dette du perdant d'un appel, et crédits gagnés par l'appelant victorieux |
| `PROPOSAL_PING_ROLE` | Nom exact du rôle à mentionner à chaque nouvelle proposition (`None` pour désactiver). Le rôle doit être mentionnable, ou le bot doit avoir la permission « Mentionner @everyone, @here et tous les rôles ». |

## Lancement

```bash
python bot.py
```

## Commandes

| Commande | Description |
|---|---|
| `/add @user` | Propose une tournée (ou autre item, ×1 à ×5) due par quelqu'un. Le mode de vote est tiré au sort : soit la proposition est validée dès qu'elle reçoit assez de réactions avec l'emoji de l'item (☕, 🍻…), sinon elle expire au bout de 10 h ; soit c'est un vote à la majorité 👍 / 👎 dépouillé au bout de 10 h (en cas d'égalité, le bot tranche au hasard) ; soit un jury de 3 membres actifs tirés au sort, seuls à pouvoir voter. L'auteur peut annuler sa proposition avec le bouton 🚫. La personne visée peut faire appel avec le bouton ⚔️ : les rôles s'inversent, et le perdant de l'appel doit la quantité doublée. |
| `/dashboardpending` | Liste les propositions en attente de validation. |
| `/dashboard [@user]` | Affiche le grand livre complet, ou les dettes d'une personne. |
| `/dashboardsummary` | Affiche les totaux par personne et le total général. |
| `/fulfill @user` | Acquitte une ou plusieurs dettes d'une personne. |
| `/history [@user] [statut]` | Historique de toutes les propositions (en vote, en cours, payées, rejetées, annulées) avec dates, votants et paiements. Avec `@user`, affiche le « casier » de la personne. |
| `/credit pay [quantité]` | Déclarer avoir payé une ou plusieurs tournées en avance (IRL). Règle d'abord ses propres dettes, sinon donne du crédit (5 maximum). Au-delà, il faut l'offrir à un membre ou au hasard parmi ceux qui doivent. |
| `/credit give [@user] [quantité]` | Offrir ses crédits : règle la plus ancienne dette du receveur, ou lui donne du crédit s'il ne doit rien. Sans `@user`, tirage au sort parmi ceux qui doivent. |
| `/credit balance [@user]` | Voir les crédits d'un membre, ou de toute la taverne. |
| `/leaderboard` | Le Hall of Shame : plus endettés, plus condamnés, meilleurs payeurs, plus gros accusateurs, votants les plus actifs, égalités tranchées par le bot. |

## Données

- `ledger.json` : les dettes validées, par identifiant Discord.
- `pending.json` : les propositions en cours de vote.
- `history.json` : l'historique de toutes les propositions terminées et de leurs paiements.
- `credits.json` : les crédits de chacun (tournées payées en avance) et les statistiques de générosité.
- `activity.json` : la date du dernier message de chaque membre (jamais le contenu), pour tirer au sort des jurés actifs.
- `messages.py` : les répliques du bot, tirées au hasard pour chaque action.
