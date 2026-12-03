import io
import os
import tempfile
import unittest
from wsgiref.util import setup_testing_defaults
class WSGITest(unittest.TestCase):
    def test_health_and_methods(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["DB_PATH"] = tmp + "/test.db"
            import wsgi
            for method, path, expected in [("GET","/api/health","200"),("GET","/","200"),("DELETE","/api/health","405")]:
                env = {}
                setup_testing_defaults(env)
                env.update(REQUEST_METHOD=method, PATH_INFO=path, **{"wsgi.input":io.BytesIO()})
                responses = []
                body = b"".join(wsgi.application(env, lambda status, headers: responses.append(status)))
                self.assertTrue(responses[0].startswith(expected))
                self.assertTrue(body)
