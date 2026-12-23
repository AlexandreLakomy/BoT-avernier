# 📋 Patch notes — BoT'avernier

## Mise à jour du 23/12/2026

### 🗳️ Nouveau système de vote pour `/add`

- **De ×1 à ×3 : vote avec le logo de l'item.** On ne vote plus avec 👍, mais avec l'emoji de l'item proposé : ☕ pour un café, 🍻 pour une tournée, 🥐 pour une viennoiserie, 🌯 pour un kebab. La proposition est validée dès qu'elle atteint le nombre de votes requis. Retirer sa réaction retire son vote.
- **De ×4 à ×5 : vote à la majorité 👍 / 👎.** Le résultat tombe seulement à la fin des 10 h :
  - plus de 👍 que de 👎 : la tournée est **validée** ;
  - plus de 👎 que de 👍 : la tournée est **rejetée** ;
  - **égalité** (y compris 0 – 0) : le BoT'avernier tranche lui-même au hasard… avec un message épique. Sa voix apparaît sur une ligne à part, « ⚖️ Voix décisive », dans le verdict et dans `/dashboard`.
- **Le verdict est annoncé** dans un embed, en réponse au message de la proposition, avec le score. La victime est mentionnée pour que personne ne le rate. L'embed est vert (validée), rouge (rejetée) ou doré (égalité).
- **Le nom des votants est affiché** : « 👍 Pour » et « 👎 Contre » pour les votes à la majorité, « 🗳️ Votants » pour les propositions de ×1 à ×3.
- **`/dashboard` affiche les votants de chaque tournée** (« Votants », ou « Pour 👍 » / « Contre 👎 » pour les votes à la majorité). Les tournées validées avant cette mise à jour n'ont pas de votants enregistrés : la ligne n'apparaît simplement pas.
- **Mention d'un rôle à chaque nouvelle proposition** (optionnelle) : le bot prévient automatiquement les membres d'un rôle choisi.
- **Le BoT'avernier a de la personnalité** 🎭 : à chaque action (nouvelle proposition, validation, annulation, verdict, égalité, vote sans aucun participant, acquittement), il pioche une réplique au hasard parmi plusieurs. Les répliques sont regroupées dans `messages.py`, facile à enrichir.
- On ne vote que pour un camp : choisir 👎 après 👍 retire automatiquement le 👍.
- Le logo de la Tournée devient 🍻 partout.
- Le menu de quantité de `/add` indique quelles quantités passent en vote à la majorité.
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
