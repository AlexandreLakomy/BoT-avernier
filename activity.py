# activity.py
# Dernière activité des membres (activity.json), pour tirer au sort des jurés actifs.
# Seule la DATE du dernier message est retenue, jamais son contenu.
#
# activity.json : {user_id: date ISO du dernier message}

from datetime import datetime, timedelta

from utils import _load_json, _save_json

ACTIVITY_FILE = "activity.json"
SAVE_INTERVAL = timedelta(minutes=5)  # Au plus une écriture du fichier par membre toutes les 5 minutes

_cache = None
_saved = {}  # user_id -> date de la dernière écriture sur disque


def _activity():
    global _cache
    if _cache is None:
        _cache = _load_json(ACTIVITY_FILE)
    return _cache


def touch(user_id):
    """Note que le membre vient d'écrire un message."""
    now = datetime.now()
    data = _activity()
    data[str(user_id)] = now.isoformat()
    last = _saved.get(user_id)
    if last is None or now - last >= SAVE_INTERVAL:
        _saved[user_id] = now
        _save_json(ACTIVITY_FILE, data)


def active_since(days):
    """Identifiants des membres ayant écrit dans les `days` derniers jours."""
    cutoff = datetime.now() - timedelta(days=days)
    return [int(uid) for uid, at in _activity().items() if datetime.fromisoformat(at) >= cutoff]
