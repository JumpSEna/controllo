"""Aggiorna estrazioni.json. Lo esegue GitHub ogni giorno, senza password e senza vedere i sistemi.

Se i due siti sono in disaccordo su un'estrazione, la scarta e riprova la volta dopo.
Se la trova su un sito solo, la segna con "uno" e la pagina lo dice.
"""
import datetime
import json
import sys
from pathlib import Path

from estrazioni import SITI, scarica_sito

FILE = Path(__file__).resolve().parent / "estrazioni.json"


def main():
    dati = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    prima = json.dumps(dati, sort_keys=True)
    oggi = datetime.date.today()
    anni = [oggi.year - 1, oggi.year] if oggi.month == 1 else [oggi.year]
    riusciti = 0
    for anno in anni:
        letture = []
        for sito in SITI:
            try:
                letture.append(scarica_sito(sito, anno))
                riusciti += bool(letture[-1])
            except Exception as x:
                print(sito, anno, x)
        for data in sorted(set().union(*letture)):
            if data in dati and not dati[data].get("uno"):
                continue
            viste = [x[data] for x in letture if data in x]
            if any((v["n"], v["j"], v["s"]) != (viste[0]["n"], viste[0]["j"], viste[0]["s"]) for v in viste):
                print("Siti in disaccordo, salto", data, viste)
                dati.pop(data, None)
                continue
            dati[data] = {**viste[0], **({"uno": 1} if len(viste) == 1 else {})}
    if json.dumps(dati, sort_keys=True) != prima:
        FILE.write_text(json.dumps(dict(sorted(dati.items())), separators=(",", ":")), encoding="utf-8")
        print("Aggiornato: ultima estrazione", max(dati))
    if not riusciti:
        sys.exit("Nessun sito ha risposto con estrazioni leggibili.")


if __name__ == "__main__":
    main()
