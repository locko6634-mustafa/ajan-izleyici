import os
import time
import unittest

import yardimci as y
from izleyici.demo import Demo, eskileri_temizle


class DemoTemizlikTest(y.GeciciTest):
    def test_eski_klasorler_silinir_yeniler_kalir(self):
        eski = self.tmp / "ajan-izleyici-demo-eski"
        yeni = self.tmp / "ajan-izleyici-demo-yeni"
        baska = self.tmp / "baska-klasor"
        for d in (eski, yeni, baska):
            d.mkdir()
        t = time.time() - 2 * 3600
        os.utime(eski, (t, t))
        os.utime(baska, (t, t))
        silinen = eskileri_temizle(self.tmp)
        self.assertEqual(silinen, ["ajan-izleyici-demo-eski"])
        self.assertFalse(eski.exists())
        self.assertTrue(yeni.exists())
        self.assertTrue(baska.exists())

    def test_demo_kendi_temel_klasorunu_olusturur(self):
        import tempfile
        import shutil
        d = Demo()
        try:
            self.assertTrue(d.kok.is_dir())
            self.assertTrue(d.isaret_dosyasi.exists())
            self.assertTrue(str(d.temel).startswith(tempfile.gettempdir()))
        finally:
            shutil.rmtree(d.temel, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
