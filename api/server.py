"""Small REST API: the React dashboard reads PostgreSQL through these endpoints."""
import os

import psycopg2
from flask import Flask, jsonify, request
from psycopg2.extras import RealDictCursor

DSN = os.getenv("DB_DSN", "host=localhost port=5433 dbname=vehicles user=vision password=vision")
app = Flask(__name__)


def run(sql, params=(), commit=False):
    conn = psycopg2.connect(DSN)
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            rows = cur.fetchall() if cur.description else []
        if commit:
            conn.commit()
        return rows
    finally:
        conn.close()


@app.get("/api/summary")
def summary():
    total = run("SELECT COUNT(*) AS n FROM vehicle_events")[0]["n"]
    return jsonify({
        "total": total,
        "by_color": run("SELECT color AS label, COUNT(*)::int AS count FROM vehicle_events GROUP BY color ORDER BY count DESC"),
        "by_type": run("SELECT vehicle_type AS label, COUNT(*)::int AS count FROM vehicle_events GROUP BY vehicle_type ORDER BY count DESC"),
        "by_direction": run("SELECT direction AS label, COUNT(*)::int AS count FROM vehicle_events GROUP BY direction"),
    })


@app.get("/api/events")
def events():
    limit = min(int(request.args.get("limit", 20)), 200)
    rows = run("SELECT * FROM vehicle_events ORDER BY id DESC LIMIT %s", (limit,))
    for r in rows:
        r["event_time"] = r["event_time"].isoformat()
    return jsonify(rows)


@app.post("/api/reset")
def reset():                      # handy for a clean demo run
    run("TRUNCATE vehicle_events RESTART IDENTITY", commit=True)
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
