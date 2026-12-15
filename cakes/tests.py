import importlib
import shutil
import tempfile
from pathlib import Path

from django.test import SimpleTestCase, override_settings
from django.urls import clear_url_caches

from . import urls


class MediaServingTests(SimpleTestCase):
    def test_media_is_served_when_debug_is_disabled(self):
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        Path(media_root, "sample.jpg").write_bytes(b"test image")

        self.addCleanup(clear_url_caches)
        self.addCleanup(importlib.reload, urls)

        with override_settings(DEBUG=False, MEDIA_ROOT=media_root):
            importlib.reload(urls)
            clear_url_caches()
            response = self.client.get("/media/sample.jpg")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "image/jpeg")
            self.assertEqual(b"".join(response.streaming_content), b"test image")
