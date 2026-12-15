"""Tiny translation layer: English and French, auto-detected from the system."""
import locale
import os

STRINGS = {
    "en": {
        "notes_list": "Notes list",
        "delete_note": "Delete note",
        "delete_title": "Delete note",
        "delete_confirm": "Permanently delete this note?",
        "new_note": "+ New note",
        "color_title": "Note colour",
        "color_live": "Note colour — applied live",
        "hex_label": "Hex:",
        "system_picker": "System colour picker…",
        "save_error_title": "Notes",
        "save_error": "Could not save:\n%s",
        "image_title": "Insert an image",
        "image_filter": "Images",
        "all_files": "All files",
        "image_error_title": "Image",
        "image_error": "Unreadable image:\n%s",
    },
    "fr": {
        "notes_list": "Liste des notes",
        "delete_note": "Supprimer la note",
        "delete_title": "Supprimer la note",
        "delete_confirm": "Supprimer définitivement cette note ?",
        "new_note": "+ Nouvelle note",
        "color_title": "Couleur de la note",
        "color_live": "Couleur de la note — appliquée en direct",
        "hex_label": "Hex :",
        "system_picker": "Sélecteur de couleur du système…",
        "save_error_title": "Notes",
        "save_error": "Enregistrement impossible :\n%s",
        "image_title": "Insérer une image",
        "image_filter": "Images",
        "all_files": "Tous les fichiers",
        "image_error_title": "Image",
        "image_error": "Image illisible :\n%s",
    },
}


def detect_language():
    """'fr' or 'en'. STICKYNOTES_LANG overrides the system language."""
    forced = os.environ.get("STICKYNOTES_LANG", "").strip().lower()[:2]
    if forced in STRINGS:
        return forced
    try:
        if os.name == "nt":
            import ctypes
            return "fr" if (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x0C else "en"
        code = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES")
                or os.environ.get("LANG") or locale.getlocale()[0] or "")
        return "fr" if code.lower().startswith("fr") else "en"
    except Exception:
        return "en"


_LANG = detect_language()


def set_language(lang):
    global _LANG
    _LANG = lang if lang in STRINGS else "en"


def tr(key):
    """Translated string for the current language (English fallback)."""
    return STRINGS.get(_LANG, STRINGS["en"]).get(key) or STRINGS["en"][key]
