import http.client
import json
import threading
import time
import unittest
import socket
from service import run, items, next_id

def get_free_port():
    s = socket.socket()
    s.bind(('', 0))
    port = s.getsockname()[1]
    s.close()
    return port

class TestService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global next_id
        items.clear()
        next_id = 1
        cls.port = get_free_port()
        # patch run or start server directly
        import http.server
        cls.server = http.server.HTTPServer(('', cls.port), cls.HandlerClass())
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    @staticmethod
    def HandlerClass():
        from service import Handler
        return Handler

    def test_01_health(self):
        conn = http.client.HTTPConnection('localhost', self.port)
        conn.request('GET', '/health')
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        data = json.loads(resp.read().decode())
        self.assertEqual(data, {"status": "ok"})
        conn.close()

    def test_02_items_crud(self):
        # GET empty items
        conn = http.client.HTTPConnection('localhost', self.port)
        conn.request('GET', '/items')
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        self.assertEqual(json.loads(resp.read().decode()), [])
        conn.close()

        # POST invalid JSON / missing name
        conn = http.client.HTTPConnection('localhost', self.port)
        conn.request('POST', '/items', body='invalid-json', headers={'Content-Type': 'application/json'})
        resp = conn.getresponse()
        self.assertEqual(resp.status, 400)
        conn.close()

        conn = http.client.HTTPConnection('localhost', self.port)
        conn.request('POST', '/items', body=json.dumps({"wrong": "field"}), headers={'Content-Type': 'application/json'})
        resp = conn.getresponse()
        self.assertEqual(resp.status, 400)
        conn.close()

        # POST valid item
        conn = http.client.HTTPConnection('localhost', self.port)
        conn.request('POST', '/items', body=json.dumps({"name": "apple"}), headers={'Content-Type': 'application/json'})
        resp = conn.getresponse()
        self.assertEqual(resp.status, 201)
        item1 = json.loads(resp.read().decode())
        self.assertEqual(item1["name"], "apple")
        self.assertIn("id", item1)
        conn.close()

        # GET item by id
        conn = http.client.HTTPConnection('localhost', self.port)
        conn.request('GET', f'/items/{item1["id"]}')
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        self.assertEqual(json.loads(resp.read().decode()), item1)
        conn.close()

        # GET non-existent item
        conn = http.client.HTTPConnection('localhost', self.port)
        conn.request('GET', '/items/999')
        resp = conn.getresponse()
        self.assertEqual(resp.status, 404)
        conn.close()

        # DELETE item
        conn = http.client.HTTPConnection('localhost', self.port)
        conn.request('DELETE', f'/items/{item1["id"]}')
        resp = conn.getresponse()
        self.assertEqual(resp.status, 204)
        conn.close()

        # DELETE non-existent item
        conn = http.client.HTTPConnection('localhost', self.port)
        conn.request('DELETE', f'/items/{item1["id"]}')
        resp = conn.getresponse()
        self.assertEqual(resp.status, 404)
        conn.close()

if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestService)
    result = unittest.TextTestRunner().run(suite)
    if result.wasSuccessful():
        print("all tests passed")
        exit(0)
    else:
        exit(1)
