"""Kontobuch – ein kleiner Buchungsdienst für das Prüflabor."""

import json
import os
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from flask import Flask, abort, jsonify, request

VERSION = "0.2.0"
DATENBANK = os.environ.get("KONTOBUCH_DB", "/daten/kontobuch.db")

app = Flask(__name__)


def verbindung():
    db = sqlite3.connect(DATENBANK)
    db.row_factory = sqlite3.Row
    db.execute(
        "CREATE TABLE IF NOT EXISTS buchungen ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " zeitpunkt TEXT NOT NULL,"
        " konto TEXT NOT NULL,"
        " cent INTEGER NOT NULL,"
        " text TEXT NOT NULL)"
    )
    return db


def als_json(zeile):
    return {
        "id": zeile["id"],
        "zeitpunkt": zeile["zeitpunkt"],
        "konto": zeile["konto"],
        "betrag": f"{Decimal(zeile['cent']) / 100:.2f}",
        "text": zeile["text"],
    }


@app.get("/gesund")
def gesund():
    return {"status": "ok", "version": VERSION}


@app.post("/buchungen")
def buchen():
    daten = request.get_json(silent=True) or {}
    konto = str(daten.get("konto", "")).strip()
    text = str(daten.get("text", "")).strip()
    try:
        betrag = Decimal(str(daten.get("betrag")))
    except InvalidOperation:
        abort(400, "betrag ist keine Zahl")
    if not konto or not text or betrag != betrag.quantize(Decimal("0.01")):
        abort(400, "konto, text und betrag mit hoechstens zwei Nachkommastellen noetig")
    zeitpunkt = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with verbindung() as db:
        cursor = db.execute(
            "INSERT INTO buchungen (zeitpunkt, konto, cent, text) VALUES (?, ?, ?, ?)",
            (zeitpunkt, konto, int(betrag * 100), text),
        )
        zeile = db.execute(
            "SELECT * FROM buchungen WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    buchung = als_json(zeile)
    print(json.dumps({"ereignis": "buchung", **buchung}, ensure_ascii=False), flush=True)
    return jsonify(buchung), 201


@app.get("/buchungen")
def buchungen():
    with verbindung() as db:
        zeilen = db.execute("SELECT * FROM buchungen ORDER BY id").fetchall()
    return jsonify([als_json(z) for z in zeilen])


@app.get("/konten/<konto>/saldo")
def saldo(konto):
    with verbindung() as db:
        summe = db.execute(
            "SELECT COALESCE(SUM(cent), 0) FROM buchungen WHERE konto = ?", (konto,)
        ).fetchone()[0]
    return {"konto": konto, "saldo": f"{Decimal(summe) / 100:.2f}"}
