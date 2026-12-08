"""One transaction per HTTP response. Schema creation is serialized across VMs."""
import json
import os
from contextlib import closing

REQUESTS = """
CREATE TABLE IF NOT EXISTS requests (
  request_id CHAR(36) PRIMARY KEY,
  request_time DATETIME(6) NOT NULL,
  method VARCHAR(32) NOT NULL,
  requested_file VARCHAR(1024) NOT NULL,
  country VARCHAR(128), client_ip VARCHAR(45), peer_ip VARCHAR(45),
  gender VARCHAR(32), age VARCHAR(32), income VARCHAR(32), is_banned BOOLEAN NOT NULL,
  client_time VARCHAR(64), time_of_day VARCHAR(8), backend_zone VARCHAR(64) NOT NULL,
  http_status SMALLINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"""
ERRORS = """
CREATE TABLE IF NOT EXISTS failed_requests (
  request_id CHAR(36) PRIMARY KEY,
  request_time DATETIME(6) NOT NULL, requested_file VARCHAR(1024) NOT NULL,
  error_code SMALLINT NOT NULL,
  FOREIGN KEY (request_id) REFERENCES requests(request_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"""
FIELDS = ("request_id", "request_time", "method", "requested_file", "country",
          "client_ip", "peer_ip", "gender", "age", "income", "is_banned",
          "client_time", "time_of_day", "backend_zone", "http_status")
INSERT = ("INSERT INTO requests (" + ", ".join(FIELDS) + ") VALUES (" +
          ", ".join(["%s"] * len(FIELDS)) + ")")


class Database:
    def __init__(self):
        from google.cloud import secretmanager
        from google.cloud.sql.connector import Connector
        from pymysql.cursors import DictCursor
        name = f"projects/{os.environ['PROJECT_ID']}/secrets/{os.environ['SQL_SECRET']}/versions/latest"
        with secretmanager.SecretManagerServiceClient() as secrets:
            self.password = secrets.access_secret_version(request={"name": name}).payload.data.decode()
        self.connector = Connector(refresh_strategy="LAZY")
        self.dict_cursor = DictCursor

    def connect(self):
        return self.connector.connect(os.environ["SQL_CONNECTION"], "pymysql", user="hw10app",
                                      password=self.password, db="hw10", charset="utf8mb4",
                                      connect_timeout=10, read_timeout=15, write_timeout=15,
                                      cursorclass=self.dict_cursor)

    def initialize(self):
        with closing(self.connect()) as conn, conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK('hw10.initialize', 60) AS acquired")
            if cur.fetchone()["acquired"] != 1:
                raise RuntimeError("Timed out waiting for HW10 schema initialization")
            try:
                cur.execute(REQUESTS)
                cur.execute(ERRORS)
            finally:
                cur.execute("SELECT RELEASE_LOCK('hw10.initialize')")

    def save(self, record):
        with closing(self.connect()) as conn, conn.cursor() as cur:
            cur.execute(INSERT, tuple(record[key] for key in FIELDS))
            if record["http_status"] != 200:
                cur.execute("INSERT INTO failed_requests "
                            "(request_id, request_time, requested_file, error_code) VALUES (%s,%s,%s,%s)",
                            tuple(record[k] for k in ("request_id", "request_time", "requested_file", "http_status")))
            conn.commit()

    def snapshot(self):
        with closing(self.connect()) as conn, conn.cursor() as cur:
            cur.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")
            cur.execute("SELECT * FROM requests ORDER BY request_time, request_id")
            requests = cur.fetchall()
            cur.execute("SELECT * FROM failed_requests ORDER BY request_time, request_id")
            errors = cur.fetchall()
            return {"requests": list(requests), "failed_requests": list(errors)}


if __name__ == "__main__":
    db = Database()
    try:
        print(json.dumps(db.snapshot(), indent=2, default=str))
    finally:
        db.connector.close()
