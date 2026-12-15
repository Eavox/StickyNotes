# Sticky Notes

*Read in English: [README.md](README.md)*

Une **recréation libre et légère de l'application Sticky Notes de Windows**,
avec des extras que l'originale n'a pas : un **sélecteur de couleur libre avec
aperçu en direct**, un stockage **JSON portable** et la **compatibilité Linux**.

<p align="center"><img src="docs/screenshot.png" alt="Deux notes, une jaune et une rose" width="640"></p>

> **Sans lien avec Microsoft.** Projet indépendant, écrit de zéro, sans code ni
> ressource de Microsoft. « Windows » et « Sticky Notes » sont des marques de
> leurs propriétaires, citées uniquement pour décrire l'inspiration du projet.

## Fonctionnalités

- **Une fenêtre sans cadre par note**, regroupées sous un seul bouton de barre des
  tâches sous Windows, avec un aperçu par note au survol. L'en-tête est coloré quand la
  note est sélectionnée, et se réduit à une fine ligne sinon.
- **N'importe quelle couleur.** Cinq couleurs prédéfinies et une case
  arc-en-ciel dans le menu `...` qui ouvre un sélecteur (palette de 72 couleurs,
  curseurs RVB, champ hexadécimal, sélecteur du système). Chaque changement
  s'applique **en direct**.
- **Texte enrichi :** gras, italique, souligné, barré, listes à puces et images
  (PNG, JPG, GIF, BMP, WebP). Le format choisi s'applique à la frappe suivante.
- **Liens cliquables :** `https://…` et `www.…` sont soulignés ; un clic les
  ouvre dans le navigateur, un glisser dessus sélectionne toujours le texte.
- **Liste des notes :** le menu `...` affiche toutes les notes, ouvertes ou
  fermées ; fermer avec `×` ne supprime jamais une note.
- **Redimensionnement par tous les bords et coins**, coins arrondis sous
  Windows. Position et taille sont mémorisées, et une note enregistrée sur un
  écran débranché revient à l'écran.
- **Sauvegarde sûre :** un fichier JSON, écrit de façon atomique sous verrou,
  avec copie de secours de la dernière version valide.
- Interface **française et anglaise**, détectée automatiquement.

### Comparé à Sticky Notes de Windows

| | Original (Microsoft) | Ce projet |
|---|---|---|
| Couleurs | Jeu de couleurs fixe | 5 prédéfinies **+ n'importe quelle couleur**, en direct |
| Stockage | Base interne, synchro compte Microsoft | **Fichier JSON simple**, local, portable |
| Compte / télémétrie | Compte Microsoft pour la synchro | Aucun, 100 % hors ligne |
| Plateformes | Windows uniquement | **Windows et Linux** |
| Code source | Fermé | **Ouvert (MIT)** |
| Texte enrichi, images, liste | Oui | Oui |
| Synchro cloud, recherche, Insights, stylet | Oui | Non inclus |

## Installation

**Windows (prêt à l'emploi) :** téléchargez `StickyNotes-windows.zip` dans les
[Releases](../../releases), décompressez, puis double-cliquez sur
`StickyNotes.exe` (gardez le dossier `_internal` à côté). Relancer l'exe ramène
les notes existantes au premier plan au lieu d'en ouvrir des copies.

**Depuis les sources (Windows et Linux) :**

```bash
pip install -r requirements.txt
python -m stickynotes
```

Sous Linux, installez aussi Tk : `sudo apt install python3-tk`.

## Utilisation

| Action | Comment |
|---|---|
| Nouvelle note | `+` dans l'en-tête, ou `Ctrl+N` |
| Couleur, liste des notes, suppression | `...` dans l'en-tête |
| Couleur libre | Case arc-en-ciel au bout de la bande de couleurs |
| Gras / italique / souligné / barré | `Ctrl+B` / `Ctrl+I` / `Ctrl+U` / `Ctrl+T` ou la barre du bas |
| Fermer un menu | `Échap` |
| Fermer la note (reste dans la liste) | `×` ou `Alt+F4` |

**Où sont mes notes ?** `%APPDATA%\StickyNotes\sticky_notes.json` (Windows),
`~/.local/share/StickyNotes/` (Linux). Mode portable : placez `sticky_notes.json`
(ou un fichier vide nommé `portable`) à côté de l'application. Variable
`STICKYNOTES_DATA_DIR` pour un dossier personnalisé, `STICKYNOTES_LANG=en|fr`
pour forcer la langue.

## Développement

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m unittest discover -s tests -t . -v
ruff check .
.\scripts\build_windows.ps1      # exécutable Windows + zip
```

## Licence

[MIT](LICENSE)
