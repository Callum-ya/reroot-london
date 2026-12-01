import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "reroot.db"


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    return connection

def initialise_database():
    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
                liked TEXT,
                requested_features TEXT,
                next_area TEXT,
                other_feedback TEXT,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.commit()

    finally:
        connection.close()

def insert_feedback(
    rating,
    liked,
    requested_features,
    next_area,
    other_feedback
):
    connection = get_connection()

    try:
        cursor = connection.execute("""
            INSERT INTO feedback (
                rating,
                liked,
                requested_features,
                next_area,
                other_feedback
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            rating,
            liked,
            requested_features,
            next_area,
            other_feedback
        ))

        connection.commit()

        return cursor.lastrowid

    finally:
        connection.close()

def get_feedback():
    connection = get_connection()

    try:
        cursor = connection.execute("""
            SELECT *
            FROM feedback
            ORDER BY created_at DESC, id DESC
        """)

        return cursor.fetchall()

    finally:
        connection.close()

if __name__ == "__main__":
    initialise_database()
    print("Database initialised successfully.")