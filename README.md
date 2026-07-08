# thermopro

Lecture passive de thermomètres **ThermoPro** (TP357, TP351S…) en Bluetooth Low
Energy depuis macOS, avec historique CSV. Aucun appairage : les sondes
diffusent température, humidité et niveau de pile dans leurs annonces BLE, le
décodage du format propriétaire est assuré par
[`thermopro-ble`](https://github.com/Bluetooth-Devices/thermopro-ble)
(projet Home Assistant).

## Installation

```bash
python3 -m venv venv
venv/bin/pip install bleak thermopro-ble home-assistant-bluetooth
```

Wrapper pratique (à placer dans un dossier du `PATH`, ex. `~/bin/thermo`) :

```bash
#!/bin/bash
exec "$HOME/projets/thermopro/venv/bin/python" "$HOME/projets/thermopro/scan.py" "$@"
```

Adapter le dictionnaire `LABELS` en tête de `scan.py` à son propre parc de
sondes (ID 4-hex du nom annoncé → nom de pièce).

## Usage

```bash
thermo               # relevé (~60 s, s'arrête dès que toutes les sondes ont répondu)
thermo --fast        # relevé court (25 s) — peut rater les sondes à signal faible
thermo --no-log      # sans écrire l'historique
thermo --quiet       # journalise sans afficher (pour un job planifié)
thermo history 24    # les 24 derniers relevés
```

L'historique s'accumule dans `history.csv` (une ligne par sonde et par
relevé) : `timestamp, device, label, temp_c, humidity_pct, battery_pct,
rssi_dbm`.

## Relevé périodique (macOS)

Exemple de LaunchAgent (`~/Library/LaunchAgents/….thermopro.plist`) lançant
`thermo --quiet` toutes les 15 min : voir `launchagent.example.plist`.

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/….thermopro.plist
```

## Pièges connus

- **Scan court** : une sonde derrière une paroi métallique (réfrigérateur)
  n'est captée que sporadiquement — garder 60 s par défaut.
- **PyObjC/CoreBluetooth** : macOS fournit des sous-classes Objective-C de
  `str` que `BluetoothServiceInfo` rejette (`TypeError: Expected str`) ;
  `scan.py` convertit systématiquement via `str()`/`bytes()`/`int()`.
- **Permission Bluetooth** : le contexte d'exécution (terminal, launchd) doit
  être autorisé dans Réglages → Confidentialité et sécurité → Bluetooth.
