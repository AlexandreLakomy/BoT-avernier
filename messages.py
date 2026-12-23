# messages.py
# Les répliques du BoT'avernier. Pour chaque action, une phrase est tirée au hasard.
#
# Variables utilisables dans les phrases (selon l'action) :
#   {victim}   : mention de la personne visée
#   {proposer} : mention de la personne qui propose
#   {payer}    : mention de la personne qui acquitte
#   {item}     : l'item et la quantité, ex. « 🍻 **Tournée ×4** »
#
# Pour ajouter une phrase, il suffit de l'ajouter à la liste correspondante.

import random

MESSAGES = {
    # Nouvelle proposition (/add)
    "proposal_new": [
        "🔔 Oyez, oyez ! {proposer} accuse {victim} et réclame {item} !",
        "📜 Une nouvelle plainte vient d'être déposée au comptoir de la taverne…",
        "🍻 Ça sent la tournée gratuite ! {proposer} a quelque chose à reprocher à {victim}.",
        "⚔️ {proposer} a jeté son gant sur la table : {victim} doit {item} !",
        "🕯️ Le tavernier essuie un verre et lève un sourcil… une nouvelle accusation vient de tomber.",
    ],

    # Proposition ×1 à ×3 validée (nombre de votes atteint)
    "threshold_validated": [
        "✅ Le peuple a parlé ! C'est gravé dans le grand livre : {victim} doit {item}.",
        "🪶 Le tavernier trempe sa plume dans l'encre… {item} pour {victim}, c'est noté !",
        "🍻 Santé ! Enfin, surtout pour les autres : {victim} régale avec {item}.",
        "📖 Une ligne de plus dans le grand livre. {victim}, ton portefeuille tremble déjà.",
        "🔨 Adjugé, validé ! {victim} doit {item} à la taverne.",
    ],

    # Proposition ×1 à ×3 expirée sans assez de votes
    "threshold_cancelled": [
        "💨 Personne n'a soutenu cette accusation… {victim} s'en tire sans une égratignure.",
        "😴 Les votants se sont endormis sur le comptoir. Proposition annulée !",
        "🍀 Le temps a filé, et {victim} avec. Pas assez de votes, la proposition tombe à l'eau.",
        "🕰️ Le sablier est vide, et les chopes aussi. Proposition annulée, faute de soutien.",
    ],

    # Vote à la majorité : plus de 👍
    "majority_validated": [
        "⚖️ Le jury de la taverne a rendu son verdict : **coupable** ! {victim} doit {item}.",
        "🍻 La majorité a parlé, {victim} : la sentence est **validée**, tu dois {item} !",
        "📣 Le peuple a tranché à main levée (et chope levée) : {victim} doit {item}. **Validé** !",
        "🔨 Le marteau du juge s'abat sur le comptoir : sentence **validée** pour {victim} ({item}).",
    ],

    # Vote à la majorité : plus de 👎
    "majority_rejected": [
        "🍀 La majorité a parlé, {victim} s'en sort : la sentence est **rejetée** !",
        "🕊️ Le jury de la taverne déclare {victim} **non coupable**… pour cette fois. Proposition **rejetée**.",
        "🛡️ {victim} a su convaincre la foule. Proposition **rejetée**, pas de {item} cette fois !",
        "🙅 La taverne a dit non ! La proposition contre {victim} est **rejetée**.",
    ],

    # Égalité (avec des votes) : le bot valide
    "tie_validated": [
        "⚖️ **Égalité parfaite !** Le BoT'avernier a lancé une pièce dans une chope… "
        "elle est retombée côté mousse. 🍻 Désolé {victim}, la sentence est **VALIDÉE** !",
        "⚖️ **Égalité !** Les anciens de la taverne ont été consultés. Après un long silence, "
        "le plus vieux a reposé sa chope et murmuré : « Il paiera. » 🔨 Tournée **VALIDÉE** !",
        "⚖️ **Égalité !** Les dés ont roulé sur le comptoir… double six. Le destin a parlé, "
        "{victim} : tournée **VALIDÉE** ! 🎲",
        "⚖️ **Égalité !** Le BoT'avernier a fait chauffer ses circuits toute la nuit. "
        "Verdict implacable : la tournée est **VALIDÉE** ! ⚡",
    ],

    # Égalité (avec des votes) : le bot rejette
    "tie_rejected": [
        "⚖️ **Égalité parfaite !** Le BoT'avernier a lancé une pièce dans une chope… "
        "elle est retombée côté fond de verre. 🍀 {victim} s'en sort, la tournée est **REJETÉE** !",
        "⚖️ **Égalité !** Dans sa grande clémence, le BoT'avernier accorde sa grâce. 🕊️ "
        "Tournée **REJETÉE** ! Remercie les dieux de la taverne, {victim}.",
        "⚖️ **Égalité !** Les dés ont roulé sur le comptoir… double un. La chance sourit à {victim} : "
        "tournée **REJETÉE** ! 🎲",
        "⚖️ **Égalité !** Le BoT'avernier a fait chauffer ses circuits toute la nuit… et s'est endormi. "
        "Dans le doute, la tournée est **REJETÉE** ! 😴",
    ],

    # Aucun vote (0 – 0) : le bot valide
    "empty_validated": [
        "🦗 Personne n'a voté… Le BoT'avernier, seul dans la taverne déserte, a décidé : "
        "tournée **VALIDÉE** ! Il fallait voter, {victim}.",
        "👻 Pas un seul vote. Le BoT'avernier a pris ça pour un feu vert : **VALIDÉE** ! "
        "À vos risques et périls…",
        "🌵 Un silence de mort dans la taverne… Le BoT'avernier a tranché seul : **VALIDÉE** ! "
        "{victim}, sors le portefeuille.",
        "🤖 Aucun humain à l'horizon. Le BoT'avernier prend le pouvoir et décrète : tournée **VALIDÉE** !",
    ],

    # Aucun vote (0 – 0) : le bot rejette
    "empty_rejected": [
        "🦗 Personne n'a voté… Le BoT'avernier, d'humeur clémente, a décidé : "
        "tournée **REJETÉE** ! Quelle chance, {victim}.",
        "👻 Pas un seul vote. Le BoT'avernier a haussé ses épaules métalliques : **REJETÉE** !",
        "🌵 Un silence de mort dans la taverne… Le BoT'avernier a eu pitié : **REJETÉE** ! "
        "{victim} l'a échappé belle.",
        "🤖 Aucun humain à l'horizon. Le BoT'avernier, trop occupé à compter ses octets, "
        "classe l'affaire : **REJETÉE** !",
    ],

    # Acquittement (/fulfill)
    "fulfilled": [
        "💸 {victim} a payé sa dette ! Le tavernier raye la ligne avec satisfaction.",
        "🍻 À la santé de {victim}, qui vient de régler {item} !",
        "📖 Une dette de moins dans le grand livre. Bien joué, {victim} !",
        "🪙 Le bruit des pièces sur le comptoir… {victim} est quitte pour {item}.",
        "🎉 Honneur retrouvé ! {victim} a acquitté {item}.",
    ],
}


def pick(action, **values):
    """Tire une phrase au hasard pour une action et y insère les valeurs."""
    return random.choice(MESSAGES[action]).format(**values)
