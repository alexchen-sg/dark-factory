import http.server
import json
import os
import urllib.parse

items = {}
next_id = 1

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        global next_id
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        if path == '/health':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok"}).encode('utf-8'))
        elif path == '/items':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(list(items.values())).encode('utf-8'))
        elif path.startswith('/items/'):
            item_id_str = path[len('/items/'):]
            try:
                item_id = int(item_id_str)
            except ValueError:
                self.send_response(404)
                self.end_headers()
                return
            if item_id in items:
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(items[item_id]).encode('utf-8'))
            else:
                self.send_response(404)
                self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        global next_id
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        if path == '/items':
            content_length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(content_length)
            try:
                data = json.loads(body.decode('utf-8'))
            except Exception:
                self.send_response(400)
                self.end_headers()
                return
            if not isinstance(data, dict) or 'name' not in data:
                self.send_response(400)
                self.end_headers()
                return
            item_id = next_id
            next_id += 1
            item = {"id": item_id, "name": data["name"]}
            items[item_id] = item
            self.send_response(201)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(item).encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()

    def do_DELETE(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        if path.startswith('/items/'):
            item_id_str = path[len('/items/'):]
            try:
                item_id = int(item_id_str)
            except ValueError:
                self.send_response(404)
                self.end_headers()
                return
            if item_id in items:
                del items[item_id]
                self.send_response(204)
                self.end_headers()
            else:
                self.send_response(404)
                self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass

def run():
    port = int(os.environ.get('PORT', 8080))
    server_address = ('', port)
    httpd = http.server.HTTPServer(server_address, Handler)
    httpd.serve_forever()

if __name__ == '__main__':
    run()
