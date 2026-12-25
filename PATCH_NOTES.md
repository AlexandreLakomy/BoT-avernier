# 📋 Patch notes — BoT'avernier

## Mise à jour du 23/12/2026

### 💳 Crédits : payer en avance

Quelqu'un qui ne doit rien paie quand même une tournée IRL ? Il gagne du **crédit**.

- **`/credit pay`** : seule la personne elle-même peut déclarer avoir payé une ou plusieurs tournées en avance.
  - S'il lui reste des dettes, le paiement règle d'abord les **plus anciennes**.
  - Sinon, elle gagne **+1 crédit** par tournée. Le crédit est **universel** : il vaut pour n'importe quel item.
  - **Maximum 5 crédits.** Au-delà, la tournée payée **doit être offerte** : à un membre au choix, ou 🎲 au hasard parmi ceux qui doivent des tournées.
- **Crédit utilisé automatiquement** : si une tournée est validée contre quelqu'un qui a du crédit, le crédit règle ses dettes les plus anciennes, et le bot l'annonce (« 💳 Crédit utilisé »).
- **`/credit give`** : offrir ses crédits, à un membre choisi ou au hasard parmi ceux qui doivent. Le crédit règle la plus ancienne dette du receveur. S'il ne doit rien, il reçoit le crédit (dans la limite de 5).
- **`/credit balance`** : les crédits d'un membre, ou de toute la taverne.
- **Tous les mouvements de crédit sont dans `/history`** : paiement en avance, cadeau (au choix ou 🎲 au hasard) et crédit utilisé automatiquement, avec qui donne, qui reçoit, et ce que ça a réglé ou crédité. Un nouveau filtre « 💳 Mouvements de crédit » les isole. Le casier d'une personne inclut les crédits qu'elle a donnés ou reçus, et affiche son crédit.
- **Crédits dans `/dashboard`** : sous chaque personne, une ligne « 💳 Crédit : 2/5 🟦🟦⬜⬜⬜ ». Quelqu'un qui ne doit rien mais a du crédit apparaît aussi, avec « 🎉 Aucune tournée à payer ».
- Une ligne de séparation sous chaque entrée de `/history` rend la lecture plus claire.
- `/leaderboard` gagne un classement 🎁 **Les plus généreux**.

### 📜 Historique et classements

- **Nouvelle commande `/history`** : l'historique de toutes les propositions, de la plus récente à la plus ancienne. Pour chacune : statut, date, cible, auteur, raison, votants, voix décisive du bot et détail des paiements (quantité, date, qui a acquitté, commentaire).
  - 🗳️ En vote • ⏳ En cours • 🟡 Partiellement payée • ✅ Payée • ❌ Rejetée • 💨 Annulée
  - Option `user` : affiche le **casier** d'une personne, avec ce qu'il lui reste à payer et ce qu'elle a déjà payé.
  - Option `status` : filtre par statut.
  - Un résumé (nombre de propositions par statut) en tête.
- **Nouvelle commande `/leaderboard`** : le 🏆 **Hall of Shame** de la taverne. Les plus endettés, les plus condamnés, les meilleurs payeurs, les plus gros accusateurs, les votants les plus actifs, et le nombre d'égalités tranchées par le BoT'avernier.
- Les dettes déjà présentes dans le grand livre sont importées automatiquement dans l'historique, avec la mention « Date inconnue ». Les tournées payées avant cette mise à jour n'y figurent pas.

### 🗳️ Nouveau système de vote pour `/add`

- **🎲 Le mode de vote est tiré au sort à chaque proposition**, quelle que soit la quantité (×1 à ×5) : l'un des trois modes ci-dessous.
- **👨‍⚖️ Le jury tiré au sort.** Le bot convoque (et mentionne) 3 membres **actifs** : ceux qui ont écrit un message ces 3 derniers jours, hors accusé, accusateur et bots. **Seuls les jurés peuvent voter** 👍 / 👎 : la réaction des autres est retirée. Le verdict tombe dès que les 3 jurés ont voté ; s'ils n'ont pas tous voté au bout de 10 h, la proposition est **annulée**. S'il n'y a pas 3 membres actifs, un autre mode est tiré à la place. Le bot ne retient que la **date** du dernier message de chacun, jamais son contenu (`activity.json`).
- **🚫 Annulation par l'auteur.** Chaque proposition a un bouton **« Annuler »**, utilisable uniquement par la personne qui l'a proposée (après confirmation). La proposition passe en « 🚫 Tournée Annulée », et `/history` l'affiche comme annulée par son auteur. Un appel en cours ne peut pas être annulé.
- **⚔️ Le droit d'appel.** Pendant le vote, la personne visée peut cliquer sur **« Je conteste »** (après confirmation, l'enjeu est affiché). Les **rôles s'inversent** : l'accusateur devient la cible, et un nouveau vote à la majorité 👍 / 👎, ouvert à tous, dure 10 h.
  - **Appel gagné** : l'accusateur d'origine doit la **quantité doublée**, et le contesteur gagne **1 crédit**.
  - **Appel perdu** : le contesteur doit la **quantité doublée**.
  - **Égalité** : le BoT'avernier tranche au hasard.
  - La proposition d'origine est fermée avec un lien vers l'appel, et apparaît comme « ⚔️ Contestée » dans `/history`. L'appel apparaît dans `/history`, `/dashboard`, `/dashboardpending`, et le crédit gagné dans les mouvements de crédit.
- **Vote avec le logo de l'item.** On ne vote plus avec 👍, mais avec l'emoji de l'item proposé : ☕ pour un café, 🍻 pour une tournée, 🥐 pour une viennoiserie, 🌯 pour un kebab. La proposition est validée dès qu'elle atteint le nombre de votes requis. Retirer sa réaction retire son vote.
- **Vote à la majorité 👍 / 👎.** Le résultat tombe seulement à la fin des 10 h :
  - plus de 👍 que de 👎 : la tournée est **validée** ;
  - plus de 👎 que de 👍 : la tournée est **rejetée** ;
  - **égalité** (y compris 0 – 0) : le BoT'avernier tranche lui-même au hasard… avec un message épique. Sa voix apparaît sur une ligne à part, « ⚖️ Voix décisive », dans le verdict et dans `/dashboard`.
- **Le verdict est annoncé** dans un embed, en réponse au message de la proposition, avec le score. La victime est mentionnée pour que personne ne le rate. L'embed est vert (validée), rouge (rejetée) ou doré (égalité).
- **Le nom des votants est affiché** : « 👍 Pour » et « 👎 Contre » pour les votes à la majorité, « 🗳️ Votants » pour les votes avec le logo.
- **`/dashboard` affiche les votants de chaque tournée** (« Votants », ou « Pour 👍 » / « Contre 👎 » pour les votes à la majorité). Les tournées validées avant cette mise à jour n'ont pas de votants enregistrés : la ligne n'apparaît simplement pas.
- **Mention d'un rôle à chaque nouvelle proposition** (optionnelle) : le bot prévient automatiquement les membres d'un rôle choisi.
- **Le BoT'avernier a de la personnalité** 🎭 : à chaque action (nouvelle proposition, validation, annulation, verdict, égalité, vote sans aucun participant, acquittement), il pioche une réplique au hasard parmi plusieurs. Les répliques sont regroupées dans `messages.py`, facile à enrichir.
- On ne vote que pour un camp : choisir 👎 après 👍 retire automatiquement le 👍.
- Le logo de la Tournée devient 🍻 partout.
- `/dashboardpending` affiche le type de vote de chaque proposition et le score en cours.

### 🐛 Bugs corrigés

- **Les propositions ne restent plus bloquées après un redémarrage du bot.**
  Avant, si le bot redémarrait pendant un vote, la proposition n'expirait jamais et le temps restant ne bougeait plus. Désormais, le bot reprend les votes en cours au démarrage, et une proposition expirée pendant qu'il était éteint est annulée tout de suite.

- **Fermer la fenêtre « Raison » ne bloque plus la proposition.**
  Avant, si on fermait la fenêtre de raison sans valider, le bouton « Proposer » restait bloqué. On peut maintenant réessayer.

- **`/fulfill` n'annonce plus de faux paiements.**
  Avant, si deux personnes acquittaient la même dette en même temps, le bot annonçait deux paiements alors qu'un seul était enregistré. Désormais :
  - si la dette a déjà été réglée entre-temps, rien n'est publié et un message te prévient ;
  - si tu acquittes plus que ce qui reste, le message public affiche la quantité réellement retirée.

- **Le compteur de `/dashboardpending` est juste.**
  Le bas de l'embed affiche maintenant le nombre total de propositions en attente, et non le nombre de propositions de la première page.

- **`/dashboard` ne plante plus avec beaucoup d'entrées.**
  `/dashboard @user` est maintenant paginé. Dans le dashboard complet, si une personne a trop de dettes pour une seule page, sa liste continue sur la page suivante avec la mention « (suite) ».

- **Les votes ne s'écrasent plus entre eux.**
  Avant, deux actions au même moment (un vote et une nouvelle proposition, par exemple) pouvaient faire disparaître l'une des deux. Chaque modification est maintenant enregistrée sans écraser les autres.

- **Les commandes sont réservées aux serveurs.**
  Elles n'apparaissent plus en message privé avec le bot, où elles provoquaient des erreurs.

### ✨ Améliorations

- **`/dashboardpending` s'actualise tout seul.** Pendant 15 minutes, le temps restant et les votes se mettent à jour chaque minute. Les propositions validées ou expirées disparaissent de la liste. Au-delà de 15 minutes, il faut relancer la commande : Discord ne permet pas de modifier une réponse de commande plus longtemps.
- **`/fulfill` permet d'acquitter plus de 5 tournées d'un coup.** Le menu propose toujours ×1 à ×5, plus une option **« Autre… »** si la dette dépasse 5. « Autre… » ouvre une fenêtre pour saisir la quantité. Le maximum (la dette de la personne) y est indiqué, et une valeur trop grande est automatiquement ramenée à ce maximum. Pour modifier la quantité saisie, il suffit de rechoisir « Autre… » : la fenêtre se rouvre, pré-remplie avec la valeur actuelle.
- **`/add` est limité à ×5 par proposition** (au lieu de ×10).
- **Lien « 🗳️ Aller voter » dans `/dashboardpending`.** Chaque proposition en attente a un lien qui mène directement au message où voter.
- Un message d'erreur clair (visible seulement par toi) s'affiche si une commande échoue.
- Les messages de confirmation et les messages d'erreur sont tous en français (« Le grand livre est vide. »).
- La description du paramètre de `/fulfill` est corrigée : on choisit la personne dont on acquitte la dette.

### 🔧 Côté technique

- Le code partagé est regroupé dans un nouveau module `utils.py` : fichiers JSON, icônes, format du temps restant et pagination.
- Les erreurs des commandes sont gérées à un seul endroit, dans `bot.py`.
- Les logs passent par le module `logging` au lieu de `print`.
- La synchronisation des commandes se fait une seule fois au démarrage, et plus à chaque reconnexion.
- Les fichiers JSON sont lus et écrits en UTF-8.
- discord.py passe à la version 2.6 minimum, nécessaire pour la mise en forme des fenêtres (`discord.ui.Label`).
- Nouveau fichier `requirements.txt` et README complété (installation, lancement, commandes).
