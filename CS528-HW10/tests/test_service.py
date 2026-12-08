import http.client
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from web_server import Application, FileServer, MissingObject


class Store:
    def __init__(self):
        self.rows, self.events, self.logs = [], [], []

    def save(self, row):
        self.rows.append(row)

    def read(self, name):
        if name != "data/0.html":
            raise MissingObject(name)
        return b"example", "text/html"

    def log(self, entry, severity):
        self.logs.append((entry, severity))

    def publish(self, event):
        self.events.append(event)


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.server = FileServer(("127.0.0.1", 0), Application("bucket", self.store),
                                 "us-central1-a", self.store)
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, **headers):
        client = http.client.HTTPConnection(*self.server.server_address)
        try:
            client.request(method,path,body=body,headers=headers)
            response=client.getresponse()
            return response.status,response.getheader("X-Server-Zone"),response.read()
        finally:
            client.close()

    def test_health_bypasses_sql_and_object_read(self):
        self.assertEqual(self.request("GET","/healthz"),(200,"us-central1-a",b"ok\n"))
        self.assertEqual(self.store.rows,[])

    def test_two_success_routes(self):
        for method,path,body in [("GET","/bucket/data/0.html",None),("POST","/",'{"filename":"data/0.html"}')]:
            self.assertEqual(self.request(method,path,body),(200,"us-central1-a",b"example"))
            self.assertEqual(self.store.rows[-1]["requested_file"],"data/0.html")

    def test_error_methods_and_denial(self):
        for method in ("PUT","DELETE","HEAD","CONNECT","OPTIONS","TRACE","PATCH"):
            self.assertEqual(self.request(method,"/data/0.html")[0],501)
        self.assertEqual(self.request("GET","/data/absent")[0],404)
        self.assertEqual(self.request("GET","/data/0.html",**{"X-country":"Iran"})[0],400)
        self.assertEqual([s for e,s in self.store.logs],7*["ERROR"]+["WARNING","CRITICAL"])
        self.assertTrue(self.store.rows[-1]["is_banned"])
        self.assertEqual(self.store.events[0]["event_id"],self.store.logs[-1][0]["event_id"])

    def test_bad_post_is_recorded(self):
        self.assertEqual(self.request("POST","/",b"{")[0],400)
        self.assertEqual(self.store.rows[0]["http_status"],400)

    def test_receipt_metadata(self):
        headers={"X-country":"Canada","X-client-IP":"192.0.2.9","X-age":"26-35",
                 "X-income":"50k-75k","X-gender":"Female","X-time":"2026-12-07 23:15:00"}
        self.request("GET","/data/0.html",**headers)
        row=self.store.rows[-1]
        self.assertEqual([row[k] for k in ["country","client_ip","age","income","gender","time_of_day"]],
                         ["Canada","192.0.2.9","26-35","50k-75k","Female","23:15:00"])

if __name__=="__main__": unittest.main()
