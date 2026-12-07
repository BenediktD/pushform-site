#!/usr/bin/env python3
"""Traegt den App-Store-Durchschnitt in beide Startseiten ein: index.html und en/index.html.

Laeuft woechentlich als GitHub-Job (.github/workflows/bewertung.yml), kann aber
auch von Hand gestartet werden:  python3 .github/scripts/bewertung.py [--trocken]

- Quelle: Apples oeffentliche Abfrage itunes.apple.com/lookup, je Land (LAENDER).
  Der angezeigte Schnitt ist ueber alle Laender nach Anzahl gewichtet und wird
  auf eine Nachkommastelle ABGERUNDET (4,95 -> 4,9), damit er nie uebertreibt.
  Die Besucher der Website schicken dabei nichts an Apple.
- Geschrieben wird nur, wenn sich der gerundete Durchschnitt geaendert hat oder
  der "Stand" aelter als 30 Tage ist (damit das Datum nicht veraltet und der
  geplante Job bei GitHub nicht mangels Aktivitaet abgeschaltet wird).
- Die Anzahl der Bewertungen wird bewusst NICHT angezeigt.
- Beide Seiten bekommen denselben Wert und Stand. Geschrieben wird erst, wenn in
  BEIDEN alle Textstellen gefunden sind; weicht nur die englische ab, wird sie
  angeglichen.
- Sicher im Fehlerfall: Antwort unbrauchbar, zu wenige Bewertungen oder eine
  Textstelle nicht genau so oft gefunden wie erwartet -> nichts schreiben.
"""
import datetime
import json
import math
import os
import re
import sys
import time
import urllib.request

APP_ID = "6785243655"
LAENDER = ["de", "at", "ch", "us", "gb", "ca", "au", "nz", "ie", "nl", "be", "lu", "fr", "it", "es",
           "pt", "se", "no", "dk", "fi", "pl", "cz", "hu", "ro", "gr", "tr", "in", "jp", "kr", "sg",
           "br", "mx", "ae", "za"]
DATEI = "index.html"
DATEI_EN = "en/index.html"   # erzeugt mit tools/website_englisch.py (App-Projekt)
MIN_BEWERTUNGEN = 5        # darunter ist der Schnitt zu wackelig – dann lieber nichts aendern
MAX_ALTER_TAGE = 30
MONATE_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def ausgabe(schluessel, wert):
    pfad = os.environ.get("GITHUB_OUTPUT")
    if pfad:
        with open(pfad, "a", encoding="utf-8") as f:
            f.write(f"{schluessel}={wert}\n")


VERSUCHE = 4               # je Land; Apple antwortet Cloud-Rechnern gelegentlich mit 403/429/5xx
WARTEN_S = [5, 20, 60]     # Pause vor dem 2., 3. und 4. Versuch


def land_holen(land):
    """Ein Land, mit Wiederholungen. Am 07.12.2026 brach der Wochenlauf ab, weil
    eine einzelne Abfrage scheiterte – lokal lief dasselbe Skript durch. Erst wenn
    alle Versuche scheitern, wird abgebrochen (nichts geschrieben)."""
    url = f"https://itunes.apple.com/lookup?id={APP_ID}&country={land}"
    req = urllib.request.Request(url, headers={"User-Agent": "pushform-site-bewertung"})
    for versuch in range(VERSUCHE):
        try:
            with urllib.request.urlopen(req, timeout=30) as antwort:
                daten = json.load(antwort)
            break
        except (OSError, ValueError) as fehler:   # Netz, TLS, HTTP-Fehler, kaputtes JSON
            if versuch == VERSUCHE - 1:
                raise SystemExit(f"Apple nicht erreichbar ({land}: {fehler}, {VERSUCHE} Versuche) – nichts geaendert.")
            print(f"{land}: {fehler} – neuer Versuch in {WARTEN_S[versuch]} s", flush=True)
            time.sleep(WARTEN_S[versuch])
    treffer = daten.get("results") or []
    if not treffer:                            # App in diesem Land nicht im Store
        return 0.0, 0
    r = treffer[0]
    return float(r.get("averageUserRating") or 0), int(r.get("userRatingCount") or 0)


def holen():
    """Gewichteter Schnitt ueber alle Laender. Faellt ein Land aus, wird abgebrochen,
    statt mit einem verzerrten Schnitt weiterzurechnen."""
    summe, anzahl = 0.0, 0
    for land in LAENDER:
        time.sleep(0.5)
        schnitt, n = land_holen(land)
        summe += schnitt * n
        anzahl += n
    if anzahl == 0:
        raise SystemExit("Keine Bewertungen gefunden – nichts geaendert.")
    return summe / anzahl, anzahl


def ersetzen(html, muster, neu, erwartet):
    gefunden = len(re.findall(muster, html))
    if gefunden != erwartet:
        raise SystemExit(f"Textstelle {muster!r}: {gefunden}x gefunden, erwartet {erwartet}x – nichts geaendert.")
    return re.sub(muster, neu, html)


def datum_en(tag):
    # US-Schreibung: "Nov 30, 2026" (Monat vor Tag)
    return f"{MONATE_EN[tag.month - 1]} {tag.day}, {tag.year}"


# Findet das englische Datum in beiden Schreibungen ("30 Nov 2026" von frueher
# und "Nov 30, 2026" seit 05.12.2026), damit der Umstieg nichts kaputt macht.
STAND_EN = r"as of ((?:\d{1,2} [A-Z][a-z]{2} \d{4})|(?:[A-Z][a-z]{2} \d{1,2}, \d{4}))"


def main():
    trocken = "--trocken" in sys.argv
    schnitt, anzahl = holen()
    if anzahl < MIN_BEWERTUNGEN:
        print(f"Nur {anzahl} Bewertungen – unveraendert gelassen.")
        ausgabe("changed", "false")
        return

    wert = f"{math.floor(schnitt * 10 + 1e-9) / 10:.1f}"   # 4.9 (abgerundet)
    wert_de = wert.replace(".", ",")            # 4,9
    fuellung = round(float(wert) / 5 * 100)     # 98 (Prozent des fuenften Sterns usw.)
    heute = datetime.date.today()

    html = open(DATEI, encoding="utf-8").read()
    alt = re.search(r'<strong>(\d,\d)</strong><span class="vh"> von 5 Sternen</span>', html)
    stand = re.search(r"Stand (\d{2})\.(\d{2})\.(\d{4})", html)
    if not alt or not stand:
        raise SystemExit("Bisherigen Wert oder Stand nicht gefunden – nichts geaendert.")
    alt_de = alt.group(1)
    stand_datum = datetime.date(int(stand.group(3)), int(stand.group(2)), int(stand.group(1)))
    alter = (heute - stand_datum).days

    print(f"Apple: {schnitt:.3f} aus {anzahl} -> {wert_de} (bisher {alt_de}, Stand {stand_datum}, {alter} Tage alt)")
    html_en = open(DATEI_EN, encoding="utf-8").read()
    alt_en = re.search(r'<strong>(\d\.\d)</strong><span class="vh"> out of 5 stars</span>', html_en)
    stand_en = re.search(STAND_EN, html_en)
    if not alt_en or not stand_en:
        raise SystemExit("Bisherigen Wert oder Stand in en/ nicht gefunden – nichts geaendert.")
    en_passt = (alt_en.group(1) == alt_de.replace(",", ".")
                and stand_en.group(1) == datum_en(stand_datum))
    if wert_de == alt_de and alter < MAX_ALTER_TAGE and en_passt:
        print("Keine Aenderung noetig.")
        ausgabe("changed", "false")
        return

    # Kopf: Badge + Bewertung (DE sichtbar, EN in data-en), genaue Sternfuellung
    html = ersetzen(html, r'<strong>\d,\d</strong><span class="vh"> von 5 Sternen</span>',
                    f'<strong>{wert_de}</strong><span class="vh"> von 5 Sternen</span>', 1)
    html = ersetzen(html, r'<strong>\d\.\d</strong><span class="vh"> out of 5 stars</span>',
                    f'<strong>{wert}</strong><span class="vh"> out of 5 stars</span>', 1)
    html = ersetzen(html, r"--fill:\d+%", f"--fill:{fuellung}%", 2)
    # Block "Was Nutzer sagen"
    html = ersetzen(html, r'<strong data-en="\d\.\d out of 5 stars">\d,\d von 5 Sternen</strong>',
                    f'<strong data-en="{wert} out of 5 stars">{wert_de} von 5 Sternen</strong>', 1)
    html = ersetzen(html, r"Stand \d{2}\.\d{2}\.\d{4}", f"Stand {heute:%d.%m.%Y}", 1)
    html = ersetzen(html, STAND_EN,
                    f"as of {datum_en(heute)}", 1)

    # Englische Startseite: dieselben Stellen, nur ohne data-en
    html_en = ersetzen(html_en, r'<strong>\d\.\d</strong><span class="vh"> out of 5 stars</span>',
                       f'<strong>{wert}</strong><span class="vh"> out of 5 stars</span>', 1)
    html_en = ersetzen(html_en, r"--fill:\d+%", f"--fill:{fuellung}%", 1)
    html_en = ersetzen(html_en, r"<strong>\d\.\d out of 5 stars</strong>",
                       f"<strong>{wert} out of 5 stars</strong>", 1)
    html_en = ersetzen(html_en, STAND_EN, f"as of {datum_en(heute)}", 1)

    zusammenfassung = f"{wert_de} (Stand {heute:%d.%m.%Y})"
    if trocken:
        print(f"Trockenlauf – wuerde schreiben: {zusammenfassung}")
        return
    open(DATEI, "w", encoding="utf-8").write(html)
    open(DATEI_EN, "w", encoding="utf-8").write(html_en)
    print(f"Geschrieben: {zusammenfassung}")
    ausgabe("changed", "true")
    ausgabe("summary", zusammenfassung)


if __name__ == "__main__":
    main()
