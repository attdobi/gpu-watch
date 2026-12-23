"""Check public routes and launchd installation with no live jobs or network."""
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import serve
import web_service as service


def request(path="/", method="GET"):
    start = Mock()
    body = serve.application({"REQUEST_METHOD": method, "PATH_INFO": path}, start)
    status, headers = start.call_args.args
    return status, dict(headers), b"".join(body)


class PublicRoutes(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.page = Path(folder.name) / "latest.public.html"
        self.private = self.page.with_name("latest.html")
        self.private.write_bytes(b"private")
        change = patch.object(serve, "PAGE", self.page)
        change.start()
        self.addCleanup(change.stop)

    def test_read_only_and_fresh(self):
        self.page.write_bytes(b"public")
        status, headers, body = request()
        self.assertEqual((status, body), ("200 OK", b"public"))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(request("/index.html", "HEAD"), (status, headers, b""))
        self.assertEqual(headers["Content-Length"], "6")
        self.page.write_bytes(b"updated")
        self.assertEqual(request()[2], b"updated")
        self.assertEqual(request("/", "POST")[0], "405 Method Not Allowed")

    def test_private_files_never_served(self):
        for path in ("/latest.html", "/settings.local.json", "/../latest.html",
                     "/.git/config", "/latest.json", "/watch.log", "/latest.public.html"):
            self.assertEqual(request(path)[0], "404 Not Found")
        self.assertEqual(request()[0], "503 Service Unavailable")
        self.page.symlink_to(self.private)
        self.assertEqual(request()[0], "503 Service Unavailable")
        self.page.unlink()
        self.page.hardlink_to(self.private)
        self.assertEqual(request()[0], "503 Service Unavailable")


class WebAgent(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.plist = Path(folder.name) / "web.plist"
        self.ctl = Mock(return_value=Mock(returncode=1))
        for obj, name, value in [(service, "PLIST", self.plist), (service, "launchctl", self.ctl),
                                 (service, "PYTHON", Path("/usr/bin/true")), (subprocess, "run", Mock())]:
            change = patch.object(obj, name, value)
            change.start()
            self.addCleanup(change.stop)

    def test_install_restart_and_stop(self):
        service.configure("install")
        job = plistlib.loads(self.plist.read_bytes())
        self.assertTrue(job["KeepAlive"] and job["RunAtLoad"])
        self.ctl.assert_called_with("bootstrap", service.DOMAIN, str(self.plist))
        self.ctl.return_value = Mock(returncode=0, stdout=f"path = {self.plist}\n\t{service.SCRIPT}\n")
        service.configure("install")
        self.ctl.assert_called_with("kickstart", "-k", service.SERVICE)
        service.configure("stop")
        self.ctl.assert_called_with("bootout", service.SERVICE)
        self.assertFalse(self.plist.exists())

    def test_refuses_another_job(self):
        other = plistlib.dumps(dict(service.configuration(), ProgramArguments=["other"]))
        self.plist.write_bytes(other)
        with self.assertRaises(SystemExit):
            service.configure("install")
        self.ctl.assert_not_called()
        self.assertEqual(self.plist.read_bytes(), other)
        self.plist.unlink()
        self.ctl.return_value = Mock(returncode=0, stdout="path = another.plist")
        with self.assertRaises(SystemExit):
            service.configure("stop")
        self.ctl.assert_called_once_with("print", service.SERVICE, check=False)

    def test_failed_bootstrap_restores_old_job(self):
        old = plistlib.dumps(dict(service.configuration(), KeepAlive=False))
        self.plist.write_bytes(old)
        loaded = Mock(returncode=0, stdout=f"path = {self.plist}\n\t{service.SCRIPT}\n")
        self.ctl.side_effect = [loaded, None, subprocess.CalledProcessError(1, "bootstrap"), None]
        with self.assertRaises(subprocess.CalledProcessError):
            service.configure("install")
        self.assertEqual(self.plist.read_bytes(), old)
        self.assertEqual([c.args[0] for c in self.ctl.call_args_list],
                         ["print", "bootout", "bootstrap", "bootstrap"])
