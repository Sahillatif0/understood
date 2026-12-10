import sqlite3


def get_notes(user):
    with sqlite3.connect("notes.db") as db:
        return db.execute("SELECT body FROM notes WHERE owner = ?", (user,)).fetchall()
