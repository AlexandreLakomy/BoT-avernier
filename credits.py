# credits.py
# Crédits : tournées payées en avance (IRL), universelles (valables pour n'importe quel item).
#
# credits.json :
# {
#     "balances":   {user_id: nombre de crédits (0 à MAX_CREDITS)},
#     "gifted":     {user_id: nombre de tournées offertes à d'autres},
#     "paid_ahead": {user_id: nombre de crédits gagnés en payant en avance},
#     "log":        [mouvements de crédit, affichés dans /history],
# }
#
# Un mouvement du journal :
# {"id", "kind": "paid_ahead" | "gift" | "random_gift" | "used" | "appeal",
#  "from": payeur, "to": bénéficiaire, "at": date,
#  "acquitted": {item: quantité de dettes réglées}, "credited": crédits ajoutés}
#
# Une "unité" payée s'applique toujours dans cet ordre :
#   1. elle règle la plus ancienne dette de la personne (n'importe quel item) ;
#   2. sinon, elle devient un crédit, dans la limite de MAX_CREDITS.

import uuid
from collections import Counter
from datetime import datetime

from history import record_payments
from utils import load_credits, load_ledger, save_credits, save_ledger

MAX_CREDITS = 5

KIND_PAID_AHEAD = "paid_ahead"
KIND_GIFT = "gift"
KIND_RANDOM_GIFT = "random_gift"
KIND_USED = "used"
KIND_APPEAL = "appeal"  # Crédit gagné en remportant un appel


def _load():
    data = load_credits()
    for key in ("balances", "gifted", "paid_ahead"):
        data.setdefault(key, {})
    data.setdefault("log", [])
    return data


def credit_bar(n):
    return "🟦" * n + "⬜" * (MAX_CREDITS - n)


def log_event(kind, from_id, to_id, acquitted=None, credited=0):
    """Ajoute un mouvement de crédit au journal (affiché dans /history)."""
    acquitted = {item: qty for item, qty in (acquitted or {}).items() if qty > 0}
    if not acquitted and not credited:
        return
    data = _load()
    data["log"].append({
        "id": f"credit-{uuid.uuid4().hex[:10]}",
        "kind": kind,
        "from": from_id,
        "to": to_id,
        "at": datetime.now().isoformat(),
        "acquitted": acquitted,
        "credited": credited,
    })
    save_credits(data)


def credit_log():
    return _load()["log"]


def balance(user_id):
    return _load()["balances"].get(str(user_id), 0)


def all_balances():
    """{user_id: crédits} des personnes ayant au moins 1 crédit, du plus grand au plus petit."""
    balances = {int(uid): n for uid, n in _load()["balances"].items() if n > 0}
    return dict(sorted(balances.items(), key=lambda kv: kv[1], reverse=True))


def gifted_stats():
    return Counter({int(uid): n for uid, n in _load()["gifted"].items()})


def bump_stat(stat, user_id, amount):
    if amount <= 0:
        return
    data = _load()
    data[stat][str(user_id)] = data[stat].get(str(user_id), 0) + amount
    save_credits(data)


def debtors(exclude=None):
    """Identifiants des personnes qui doivent au moins une tournée."""
    return [int(uid) for uid, entries in load_ledger().items() if entries and int(uid) != exclude]


def _acquit_oldest(ledger, user_id, units):
    """Règle jusqu'à `units` unités des plus anciennes dettes (modifie `ledger`).

    Retourne (Counter {item: quantité réglée}, Counter {history_id: quantité})."""
    uid = str(user_id)
    acquitted, payments = Counter(), Counter()
    entries = ledger.get(uid, [])
    while units > 0 and entries:
        entry = entries[0]
        taken = min(entry["amount"], units)
        entry["amount"] -= taken
        units -= taken
        acquitted[entry["item"]] += taken
        if entry.get("history_id"):
            payments[entry["history_id"]] += taken
        if entry["amount"] <= 0:
            entries.pop(0)
    if uid in ledger and not ledger[uid]:
        del ledger[uid]
    return acquitted, payments


def deliver(target_id, payer_id, units, comment):
    """Applique `units` unités payées par `payer_id` à `target_id` :
    d'abord ses plus anciennes dettes, puis du crédit (jusqu'à MAX_CREDITS).

    Retourne (Counter {item: quantité réglée}, crédits ajoutés, unités non livrées)."""
    ledger = load_ledger()
    acquitted, payments = _acquit_oldest(ledger, target_id, units)
    delivered = sum(acquitted.values())
    if delivered:
        save_ledger(ledger)
        record_payments(list(payments.items()), payer_id, comment)
    left = units - delivered

    credited = 0
    if left > 0:
        data = _load()
        current = data["balances"].get(str(target_id), 0)
        credited = min(left, MAX_CREDITS - current)
        if credited > 0:
            data["balances"][str(target_id)] = current + credited
            save_credits(data)
        left -= credited
    return acquitted, credited, left


def take_credits(user_id, amount):
    """Retire `amount` crédits (déjà vérifiés comme disponibles)."""
    data = _load()
    data["balances"][str(user_id)] = max(0, data["balances"].get(str(user_id), 0) - amount)
    save_credits(data)


def use_credits_on_debts(user_id):
    """Utilise automatiquement les crédits de la personne sur ses plus anciennes dettes.

    Retourne Counter {item: quantité réglée} (vide si aucun crédit utilisé)."""
    data = _load()
    available = data["balances"].get(str(user_id), 0)
    if available <= 0:
        return Counter()

    ledger = load_ledger()
    acquitted, payments = _acquit_oldest(ledger, user_id, available)
    used = sum(acquitted.values())
    if used:
        save_ledger(ledger)
        data["balances"][str(user_id)] = available - used
        save_credits(data)
        record_payments(list(payments.items()), user_id, "💳 Réglée avec un crédit")
        log_event(KIND_USED, user_id, user_id, acquitted)
    return acquitted
