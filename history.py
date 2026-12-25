# history.py
# Historique de toutes les propositions (history.json), indépendant du grand livre :
# une tournée payée disparaît du grand livre, mais reste dans l'historique.
#
# Une entrée de l'historique :
# {
#     "id": identifiant de la proposition,
#     "user_id", "item", "amount", "reason", "added_by",
#     "proposed_at": date de la proposition (None si inconnue),
#     "resolved_at": date de la décision,
#     "mode": "threshold" | "ratio" | "jury" | "appeal",
#     "withdrawn": True si la proposition a été annulée par son auteur,
#     "appealed": True si la proposition a été contestée (elle est alors remplacée par l'appel),
#     "appeal": {"appellant", "respondent", "won"} pour la dette issue d'un appel,
#     "jurors": [...] pour un vote par jury,
#     "status": "validated" | "rejected" | "cancelled",
#     "votes_for": [...], "votes_against": [...] (vote à la majorité uniquement),
#     "tie_breaker": True si le BoT'avernier a départagé une égalité,
#     "payments": [{"amount", "by", "at", "comment"}],
#     "legacy": True si l'entrée vient du grand livre d'avant l'historique,
# }

import uuid
from datetime import datetime

from utils import load_history, load_ledger, load_pending, save_history, save_ledger

STATUS_VALIDATED = "validated"
STATUS_REJECTED = "rejected"
STATUS_CANCELLED = "cancelled"
STATUS_VOTING = "voting"  # Uniquement pour l'affichage (propositions encore dans pending.json)

# États affichés
STATE_VOTING = "voting"
STATE_IN_PROGRESS = "in_progress"
STATE_PARTIAL = "partial"
STATE_PAID = "paid"
STATE_REJECTED = "rejected"
STATE_CANCELLED = "cancelled"
STATE_APPEALED = "appealed"  # Contestée : remplacée par un appel


# ============================================================
# 🔵 ENREGISTREMENT
# ============================================================
def record_proposal(proposal_id, entry, status, votes_for, votes_against=None, tie_breaker=False, extra=None):
    """Enregistre l'issue d'une proposition (validée, rejetée ou annulée).

    `extra` : champs supplémentaires (ex. appealed, appeal, jurors)."""
    record = {
        "id": proposal_id,
        "user_id": entry["user_id"],
        "item": entry["item"],
        "amount": entry["amount"],
        "reason": entry.get("reason"),
        "added_by": entry["added_by"],
        "proposed_at": entry.get("timestamp") or None,
        "resolved_at": datetime.now().isoformat(),
        "mode": entry.get("mode"),
        "status": status,
        "votes_for": list(votes_for),
        "payments": [],
    }
    if votes_against is not None:
        record["votes_against"] = list(votes_against)
    if tie_breaker:
        record["tie_breaker"] = True
    if extra:
        record.update(extra)

    history = load_history()
    history[proposal_id] = record
    save_history(history)


def record_payments(payments, payer_id, comment=None):
    """Ajoute des paiements à l'historique. `payments` : liste de (history_id, quantité)."""
    history = load_history()
    now = datetime.now().isoformat()
    for history_id, amount in payments:
        if history_id in history:
            history[history_id]["payments"].append(
                {"amount": amount, "by": payer_id, "at": now, "comment": comment or None}
            )
    save_history(history)


def migrate_legacy_ledger():
    """Importe dans l'historique les dettes du grand livre qui n'y sont pas encore.

    Leur date est inconnue et leur quantité est celle qui restait due au moment de l'import.
    Retourne le nombre d'entrées importées."""
    ledger = load_ledger()
    history = load_history()
    imported = 0

    for user_id, entries in ledger.items():
        for entry in entries:
            if "history_id" in entry:
                continue
            history_id = f"legacy-{uuid.uuid4().hex[:10]}"
            record = {
                "id": history_id,
                "user_id": int(user_id),
                "item": entry["item"],
                "amount": entry["amount"],
                "reason": entry.get("reason"),
                "added_by": entry["added_by"],
                "proposed_at": None,
                "resolved_at": None,
                "mode": None,
                "status": STATUS_VALIDATED,
                "votes_for": entry.get("votes_for", []),
                "payments": [],
                "legacy": True,
            }
            if "votes_against" in entry:
                record["votes_against"] = entry["votes_against"]
            if entry.get("tie_breaker"):
                record["tie_breaker"] = True
            history[history_id] = record
            entry["history_id"] = history_id
            imported += 1

    if imported:
        save_history(history)
        save_ledger(ledger)
    return imported


# ============================================================
# 🔵 LECTURE
# ============================================================
def paid_amount(record):
    return sum(p["amount"] for p in record.get("payments", []))


def record_state(record):
    status = record["status"]
    if status == STATUS_VOTING:
        return STATE_VOTING
    if status == STATUS_REJECTED:
        return STATE_REJECTED
    if status == STATUS_CANCELLED:
        return STATE_APPEALED if record.get("appealed") else STATE_CANCELLED
    paid = paid_amount(record)
    if paid >= record["amount"]:
        return STATE_PAID
    return STATE_PARTIAL if paid > 0 else STATE_IN_PROGRESS


def all_records():
    """Historique + propositions encore en cours de vote, de la plus récente à la plus ancienne."""
    records = list(load_history().values())

    for proposal_id, entry in load_pending().items():
        record = {
            "id": proposal_id,
            "user_id": entry["user_id"],
            "item": entry["item"],
            "amount": entry["amount"],
            "reason": entry.get("reason"),
            "added_by": entry["added_by"],
            "proposed_at": entry.get("timestamp") or None,
            "expires_at": entry.get("expires_at"),
            "mode": entry.get("mode"),
            "status": STATUS_VOTING,
            "payments": [],
        }
        if entry.get("jurors"):
            record["jurors"] = entry["jurors"]
        if entry.get("mode") == "appeal":  # Appel en cours : la quantité affichée est l'enjeu
            record["amount"] = entry.get("stake", entry["amount"])
            record["appeal"] = {"appellant": entry["added_by"], "respondent": entry["user_id"], "won": None}
        if "votes_up" in entry:  # Majorité, jury ou appel
            record["votes_for"] = entry.get("votes_up", [])
            record["votes_against"] = entry.get("votes_down", [])
        else:
            record["votes_for"] = entry.get("votes", [])
        records.append(record)

    # Les entrées sans date (import de l'ancien grand livre) sont considérées comme les plus anciennes
    records.sort(key=lambda r: r.get("proposed_at") or "", reverse=True)
    return records
