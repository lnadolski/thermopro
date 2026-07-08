#!/usr/bin/env python3
"""Lecture des thermomètres ThermoPro BLE + historique CSV.

Les sondes ThermoPro (TP357, TP351S…) diffusent température, humidité et
niveau de pile dans leurs annonces Bluetooth Low Energy : la lecture est
purement passive, sans appairage ni connexion. Le décodage du format
propriétaire est délégué à la bibliothèque `thermopro-ble` (projet
Home Assistant).

Usage:
  thermo               relevé (~60 s), affiche et journalise dans history.csv
  thermo --fast        relevé court (25 s) — peut rater les sondes à signal faible
  thermo --no-log      relevé sans écrire l'historique
  thermo --quiet       relevé journalisé sans affichage (mode LaunchAgent)
  thermo history [N]   affiche les N derniers relevés (défaut 12)
"""
import asyncio
import csv
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
HISTORY = BASE / "history.csv"
FIELDS = ["timestamp", "device", "label", "temp_c", "humidity_pct", "battery_pct", "rssi_dbm"]

# Étiquettes par identifiant court : les 4 hex entre parenthèses du nom
# annoncé (ex. « TP357 (C405) » → C405). À adapter à son propre parc ;
# une sonde inconnue est affichée avec son ID brut.
LABELS = {
    "C405": "bureau",
    "EE25": "pièce EE25",
    "ACE1": "frigo",
}

# Nombre de sondes attendues : le scan s'arrête dès qu'elles ont toutes
# répondu, sans attendre la durée maximale.
EXPECTED_SENSORS = len(LABELS)


def short_id(name: str) -> str:
    """Extrait l'identifiant 4-hex du nom annoncé (« TP357 (C405) » → « C405 »)."""
    if "(" in name and ")" in name:
        return name.split("(")[1].split(")")[0]
    return name or "?"


def show_history(n: int) -> None:
    """Affiche les n dernières lignes de l'historique CSV."""
    if not HISTORY.exists():
        print("Pas encore d'historique.")
        return
    with HISTORY.open() as f:
        rows = list(csv.DictReader(f))
    for r in rows[-n:]:
        print(f"{r['timestamp']}  {r['label']:<12} {r['temp_c']:>6} °C  "
              f"{r['humidity_pct']:>3} %HR  pile {r['battery_pct']:>3} %")


async def scan(duration: int) -> dict:
    """Scanne le BLE au plus `duration` secondes ; renvoie {nom: mesures}."""
    from bleak import BleakScanner
    from home_assistant_bluetooth import BluetoothServiceInfo
    from thermopro_ble import ThermoProBluetoothDeviceData

    devices: dict = {}

    def on_adv(device, adv):
        # Appelé par bleak pour CHAQUE annonce BLE captée (tous appareils
        # confondus) ; on ne garde que celles qu'un parseur ThermoPro accepte.
        try:
            # Piège macOS : CoreBluetooth (via PyObjC) fournit des sous-classes
            # Objective-C (objc.pyobjc_unicode…) que la validation stricte de
            # BluetoothServiceInfo rejette (« TypeError: Expected str »).
            # D'où les conversions str()/bytes()/int() systématiques.
            info = BluetoothServiceInfo(
                name=str(adv.local_name or device.name or ""),
                address=str(device.address),
                rssi=int(adv.rssi),
                manufacturer_data={int(k): bytes(v) for k, v in adv.manufacturer_data.items()},
                service_data={str(k): bytes(v) for k, v in adv.service_data.items()},
                service_uuids=[str(u) for u in adv.service_uuids],
                source="local",
            )
            parser = ThermoProBluetoothDeviceData()
            if not parser.supported(info):
                return
            update = parser.update(info)
        except Exception:
            # Une annonce malformée ne doit pas tuer le scan : on l'ignore.
            return
        entry = devices.setdefault(info.name, {"rssi": info.rssi})
        entry["rssi"] = info.rssi
        for key, val in update.entity_values.items():
            entry[val.name] = val.native_value

    scanner = BleakScanner(detection_callback=on_adv)
    await scanner.start()
    for _ in range(duration):
        await asyncio.sleep(1)
        if len(devices) >= EXPECTED_SENSORS:
            break
    await scanner.stop()
    return devices


def main() -> None:
    args = sys.argv[1:]
    if args and args[0] == "history":
        show_history(int(args[1]) if len(args) > 1 else 12)
        return

    # 60 s par défaut : une sonde derrière une paroi métallique (frigo)
    # n'est captée que sporadiquement, un scan court la rate souvent.
    duration = 25 if "--fast" in args else 60
    devices = asyncio.run(scan(duration))
    if not devices:
        print("AUCUN ThermoPro détecté (Bluetooth actif ? sondes à portée ?)", file=sys.stderr)
        sys.exit(1)

    now = datetime.now().astimezone().isoformat(timespec="seconds")
    rows = []
    for name in sorted(devices):
        d = devices[name]
        rows.append({
            "timestamp": now,
            "device": name,
            "label": LABELS.get(short_id(name), short_id(name)),
            "temp_c": d.get("Temperature", ""),
            "humidity_pct": d.get("Humidity", ""),
            "battery_pct": d.get("Battery", ""),
            "rssi_dbm": d.get("rssi", ""),
        })

    if "--no-log" not in args:
        new_file = not HISTORY.exists()
        with HISTORY.open("a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            if new_file:
                writer.writeheader()
            writer.writerows(rows)

    if "--quiet" not in args:
        for r in rows:
            print(f"{r['label']:<12} {r['temp_c']:>6} °C  {r['humidity_pct']:>3} %HR  "
                  f"pile {r['battery_pct']:>3} %  ({r['device']}, {r['rssi_dbm']} dBm)")
        missing = EXPECTED_SENSORS - len(rows)
        if missing > 0:
            print(f"⚠ {missing} sonde(s) non détectée(s) pendant ce scan", file=sys.stderr)


if __name__ == "__main__":
    main()
