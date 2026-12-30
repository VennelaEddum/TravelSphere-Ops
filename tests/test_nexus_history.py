import sqlite3

from backend.services import nexus


def test_history_filters_user_date_and_case_insensitive_text(monkeypatch):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE ai_chats(
            id INTEGER PRIMARY KEY,
            user_id INTEGER,
            sender TEXT,
            text TEXT,
            source TEXT,
            created_at TEXT
        )
        """
    )
    connection.executemany(
        """
        INSERT INTO ai_chats(id,user_id,sender,text,source,created_at)
        VALUES(?,?,?,?,?,?)
        """,
        [
            (1, 7, "user", "Needle first", "", "2026-12-29 10:00:00"),
            (2, 7, "assistant", "A NEEDLE second", "", "2026-12-29 09:00:00"),
            (3, 8, "user", "Needle other user", "", "2026-12-29 08:00:00"),
            (4, 7, "user", "Needle other date", "", "2026-12-28 08:00:00"),
            (5, 7, "user", "100% complete", "", "2026-12-29 11:00:00"),
        ],
    )

    def query(sql, params=()):
        return [dict(row) for row in connection.execute(sql, params).fetchall()]

    monkeypatch.setattr(nexus, "_q", query)

    history = nexus.history({"userId": 7}, "2026-12-29", "needle")

    assert [message["id"] for message in history] == [2, 1]
    assert all(message["created_at"].startswith("2026-12-29") for message in history)
    assert [
        message["id"]
        for message in nexus.history({"userId": 7}, "2026-12-29", "100%")
    ] == [5]
