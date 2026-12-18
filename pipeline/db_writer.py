"""Asynchronous PostgreSQL writer: the video loop only puts events on a queue,
a background thread does the (slow) INSERTs so inference never blocks on the DB."""
import os
import queue
import threading
import time

import psycopg2

DSN = os.getenv("DB_DSN", "host=localhost port=5433 dbname=vehicles user=vision password=vision")
SQL = """INSERT INTO vehicle_events (vehicle_id, vehicle_type, color, direction, confidence, event_time)
         VALUES (%(vehicle_id)s, %(vehicle_type)s, %(color)s, %(direction)s, %(confidence)s, %(event_time)s)"""


class EventWriter(threading.Thread):
    def __init__(self, dsn=DSN, dry_run=False):
        super().__init__(daemon=True)
        self.dsn, self.dry_run = dsn, dry_run
        self.q = queue.Queue()
        self.conn = None

    def submit(self, event):
        self.q.put(event)

    def stop(self):
        self.q.put(None)
        self.join(timeout=5)

    def _connect(self):
        while self.conn is None:
            try:
                self.conn = psycopg2.connect(self.dsn)
            except psycopg2.Error as e:
                print(f"[db] connect failed ({e}); retrying in 3s")
                time.sleep(3)

    def run(self):
        while True:
            event = self.q.get()
            if event is None:
                break
            if self.dry_run:
                print("[event]", event)
                continue
            for _ in range(3):                      # small retry loop
                try:
                    self._connect()
                    with self.conn.cursor() as cur:
                        cur.execute(SQL, event)
                    self.conn.commit()
                    break
                except psycopg2.Error as e:
                    print(f"[db] insert failed: {e}")
                    self.conn = None
