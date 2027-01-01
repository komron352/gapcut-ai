"""Runs the phone's Python code against a fake model server. Run ./prepare.sh first."""
import http.server
import json
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor/python"), str(ROOT / "app/src/main/python")]
import ddgs  # noqa: E402
import jarvis_core  # noqa: E402
import tajik_text  # noqa: E402

requests, replies = [], []


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        code, message = replies.pop(0)
        if code == 0:  # the server drops the connection
            self.close_connection = True
            return
        body = json.dumps({"choices": [{"message": message}]}).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Phone:
    def __init__(self):
        self.calls, self.events = [], []

    def event(self, text):
        self.events.append(json.loads(text))

    def run(self, name, arguments):
        self.calls.append((name, json.loads(arguments)))
        return "done"


def call(name, **arguments):
    return 200, {"content": None, "tool_calls": [{"id": "1", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}]}


class Core(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def ask(self, *script, history=(), **settings):
        requests.clear()
        replies[:] = script
        self.phone = Phone()
        settings = {"key": "k", "host": f"http://127.0.0.1:{self.server.server_port}", **settings}
        return json.loads(jarvis_core.ask("савол", json.dumps(list(history)), json.dumps(settings), self.phone))

    def test_phone_tool(self):
        reply = self.ask(call("set_alarm", hour=7, minute=30), (200, {"content": "**Тайёр**", "tool_calls": None}),
                         history=[{"role": "user", "text": "а"}, {"role": "assistant", "text": "б"}])
        self.assertEqual(reply, {"text": "Тайёр", "tools": ["set_alarm"]})
        self.assertEqual(self.phone.calls, [("set_alarm", {"hour": 7, "minute": 30})])
        self.assertEqual(self.phone.events, [{"name": "set_alarm", "phase": "start"}, {"name": "set_alarm", "phase": "end", "ok": True}])
        self.assertEqual([m["role"] for m in requests[0]["messages"]], ["system", "user", "assistant", "user"])

    def test_calculator(self):
        self.ask(call("calculator", expression="12*12"), (200, {"content": "144"}))
        self.assertIn("144", requests[1]["messages"][-1]["content"])

    def test_warm_and_dropped_connection(self):
        jarvis_core.warm("{}")
        jarvis_core.warm(json.dumps({"key": "k", "host": "http://127.0.0.1:1"}))
        jarvis_core.warm(json.dumps({"key": "k", "host": f"http://127.0.0.1:{self.server.server_port}"}))
        self.assertEqual(self.ask((0, None), (200, {"content": "б"}))["text"], "б")
        self.assertEqual(requests[0]["reasoning_effort"], "low")
        self.assertIn("интернет", self.ask((0, None), (0, None))["error"])

    def test_errors(self):
        for code, word in ((401, "Калиди"), (429, "Лимити"), (500, "Сервери")):
            self.assertIn(word, self.ask((code, {}))["error"])
        self.assertIn("интернет", self.ask(host="http://127.0.0.1:1")["error"])
        self.assertTrue(self.ask(key="")["settings"])


class Text(unittest.TestCase):
    def test_numbers(self):
        for n, words in ((0, "сифр"), (21, "бисту як"), (30, "сӣ"), (34, "сӣю чор"), (105, "саду панҷ"), (1000, "ҳазор"),
                         (2026, "ду ҳазору бисту шаш"), (1250000, "як миллиону дусаду панҷоҳ ҳазор")):
            self.assertEqual(tajik_text.number(n), words)

    def test_speech(self):
        self.assertEqual(tajik_text.parts("Соати 14:30, 5-ум январ. **YouTube** −3,5°C!"),
                         ["соати чордаҳ сӣ панҷум январ", "ютуб минус се вергул панҷ дараҷа"])
        self.assertEqual(tajik_text.parts("+992"), ["ҷамъ нуҳсаду наваду ду"])
        self.assertEqual(tajik_text.parts("Занг: +992901"), ["занг", "нуҳ нуҳ ду нуҳ сифр як"])

    def test_long(self):
        self.assertTrue(all(len(p) <= 160 for p in tajik_text.parts("калимаи дароз " * 60)))

    def test_search_page(self):
        page = '<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.tj%2F&amp;rut=1">A <b>b</b></a><a class="result__snippet" href="x">s &amp; t</a>'
        self.assertEqual(list(ddgs.parse(page)), [{"title": "A b", "href": "https://a.tj/", "body": "s & t"}])


if __name__ == "__main__":
    unittest.main()
