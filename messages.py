# messages.py
# Les répliques du BoT'avernier. Pour chaque action, une phrase est tirée au hasard.
#
# Variables utilisables dans les phrases (selon l'action) :
#   {victim}   : mention de la personne visée
#   {proposer} : mention de la personne qui propose
#   {payer}    : mention de la personne qui acquitte
#   {item}     : l'item et la quantité, ex. « 🍻 **Tournée ×4** »
#   {target}   : mention de la personne qui reçoit un crédit offert
#   {appellant}  : mention de la personne qui fait appel (droit d'appel)
#   {respondent} : mention de l'accusateur d'origine, visé par l'appel
#   {jurors}   : mentions des jurés tirés au sort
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

    # Vote avec le logo : proposition validée (nombre de votes atteint)
    "threshold_validated": [
        "✅ Le peuple a parlé ! C'est gravé dans le grand livre : {victim} doit {item}.",
        "🪶 Le tavernier trempe sa plume dans l'encre… {item} pour {victim}, c'est noté !",
        "🍻 Santé ! Enfin, surtout pour les autres : {victim} régale avec {item}.",
        "📖 Une ligne de plus dans le grand livre. {victim}, ton portefeuille tremble déjà.",
        "🔨 Adjugé, validé ! {victim} doit {item} à la taverne.",
    ],

    # Vote avec le logo : proposition expirée sans assez de votes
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

    # Paiement en avance (/credit pay) — {payer}
    "credit_added": [
        "💳 {payer} a payé une tournée en avance ! Un vrai seigneur de la taverne.",
        "🍻 {payer} régale sans rien devoir… le crédit est noté dans le grand livre.",
        "🪙 {payer} pose des pièces sur le comptoir « pour plus tard ». Le tavernier approuve.",
        "👑 {payer} paie sans qu'on lui demande rien. Quelqu'un vérifie qu'il n'a pas de fièvre ?",
    ],

    # Crédit offert à une personne choisie — {payer}, {target}
    "credit_gift": [
        "🎁 {payer} offre une tournée à {target} ! Quelle générosité.",
        "💝 Un ange passe… {payer} paie pour {target}.",
        "🤝 {payer} tend une chope à {target} : « Celle-là, c'est pour moi. »",
    ],

    # Crédit offert au hasard — {payer}, {target}
    "credit_random": [
        "🎲 La roue de la taverne a tourné… et c'est {target} qui profite de la générosité de {payer} !",
        "🍀 Jour de chance pour {target} : {payer} lui offre une tournée au hasard !",
        "🎰 Jackpot ! Le BoT'avernier a tiré au sort {target}, et {payer} régale.",
    ],

    # Crédit utilisé automatiquement sur une nouvelle dette — {victim}, {item}
    "credit_used": [
        "💳 {victim} avait du crédit en réserve : {item} réglé d'office !",
        "🛡️ Le crédit de {victim} le protège : {item} déjà payé !",
        "😎 {victim} avait anticipé le coup : {item} réglé avec son crédit.",
    ],
}


MESSAGES.update({
    # Proposition annulée par son auteur — {victim}, {proposer}, {item}
    "proposal_withdrawn": [
        "🏳️ {proposer} retire sa plainte contre {victim}. La paix revient dans la taverne.",
        "🤝 {proposer} a eu pitié : {victim} échappe à {item}.",
        "🙊 Finalement, {proposer} a préféré se taire. Proposition annulée !",
        "📜 {proposer} déchire sa plainte devant tout le monde. {victim} respire.",
    ],
    # Nouvelle proposition jugée par un jury — {victim}, {proposer}, {item}, {jurors}
    "jury_new": [
        "👨‍⚖️ La cour est convoquée ! {jurors}, vous êtes appelés à juger {victim} pour {item}.",
        "📯 Trois âmes ont été tirées au sort pour rendre la justice : {jurors}. Le sort de {victim} est entre vos mains !",
        "⚖️ Silence dans la taverne ! {proposer} accuse {victim}, et le jury ({jurors}) va trancher.",
        "🎲 Le destin a désigné {jurors} comme jurés. {victim} risque {item}…",
    ],
    # Jury : tournée validée — {victim}, {item}
    "jury_validated": [
        "👨‍⚖️ Le jury a délibéré : {victim} est reconnu **coupable** ! {item} au grand livre.",
        "🔨 Coup de maillet ! Le jury condamne {victim} à {item}.",
        "📜 Verdict du jury : {victim} paiera {item}. La justice de la taverne est passée.",
    ],
    # Jury : tournée rejetée — {victim}, {proposer}
    "jury_rejected": [
        "🕊️ Le jury acquitte {victim}. {proposer} repart bredouille.",
        "👨‍⚖️ Non coupable ! Le jury a pris la défense de {victim}.",
        "🙅 Le jury n'a pas été convaincu par {proposer}. {victim} est libre !",
    ],
    # Jury : tous les jurés n'ont pas voté à temps — {victim}, {jurors}
    "jury_incomplete": [
        "😴 Le jury s'est endormi sur le comptoir… La proposition contre {victim} est annulée.",
        "🦗 Tous les jurés n'ont pas rendu leur vote à temps. Affaire classée !",
        "🚪 Un juré a quitté la salle avant la fin… Procès annulé, {victim} s'en sort.",
    ],
    # Droit d'appel : appel lancé — {appellant}, {respondent}, {item} (enjeu, quantité doublée)
    "appeal_new": [
        "⚔️ {appellant} conteste ! Les rôles s'inversent : c'est maintenant {respondent} qui est sur le banc des accusés. Enjeu : {item} !",
        "📢 Objection ! {appellant} fait appel contre {respondent}. Le perdant devra {item}.",
        "🔥 Retournement de situation ! {appellant} accuse {respondent} de calomnie. Qui paiera {item} ?",
        "🥊 {appellant} refuse la sentence et provoque {respondent} en duel ! Le perdant paiera {item}.",
    ],
    # Appel gagné — {appellant}, {respondent}, {item}
    "appeal_won": [
        "🏆 L'appel est **fondé** ! {appellant} est blanchi, et {respondent} paiera {item} pour sa fausse accusation.",
        "🔄 Retour à l'envoyeur ! {respondent} voulait faire payer {appellant}… c'est lui qui doit {item} !",
        "😈 Arroseur arrosé : {respondent} doit maintenant {item}, et {appellant} gagne un crédit.",
    ],
    # Appel perdu — {appellant}, {respondent}, {item}
    "appeal_lost": [
        "💀 L'appel est **rejeté** ! {appellant} a joué… et perdu. Il doit maintenant {item}.",
        "🤡 Contester, c'était risqué : {appellant} écope de {item}. {respondent} avait raison !",
        "📉 La taverne a parlé : {appellant} paiera {item}. Il aurait mieux fait de se taire.",
    ],
    # Appel : égalité, le bot donne raison à l'appelant — {appellant}, {respondent}, {item}
    "appeal_tie_won": [
        "⚖️ **Égalité !** Le BoT'avernier a pesé les deux camps… et donne raison à {appellant} ! {respondent} paiera {item}.",
        "🎲 Le BoT'avernier lance les dés pour départager… 6 ! L'appel de {appellant} passe, {respondent} doit {item}.",
    ],
    # Appel : égalité, le bot donne tort à l'appelant — {appellant}, {respondent}, {item}
    "appeal_tie_lost": [
        "⚖️ **Égalité !** Le BoT'avernier a tranché : l'appel de {appellant} est rejeté. Il doit {item}.",
        "🎲 Le BoT'avernier lance les dés pour départager… 1 ! Pas de chance {appellant}, c'est {item} pour toi.",
    ],
})


def pick(action, **values):
    """Tire une phrase au hasard pour une action et y insère les valeurs."""
    return random.choice(MESSAGES[action]).format(**values)
