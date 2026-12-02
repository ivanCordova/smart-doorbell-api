import unittest
from unittest.mock import patch

from app.relay import accionar_relay, url_relay


class UrlRelayTest(unittest.TestCase):
    def test_ip_por_defecto(self):
        self.assertEqual(
            url_relay("http://192.168.68.108/mjpeg", "on"),
            "http://192.168.68.108/relay/on",
        )

    def test_puerto_del_stream_se_ignora(self):
        self.assertEqual(
            url_relay("http://10.0.0.5:8080/mjpeg", "off"),
            "http://10.0.0.5/relay/off",
        )

    def test_puerto_81_del_mjpeg_no_choca_con_el_rele(self):
        self.assertEqual(
            url_relay("http://192.168.8.32:81/mjpeg", "on"),
            "http://192.168.8.32/relay/on",
        )

    def test_conserva_credenciales_y_ipv6(self):
        self.assertEqual(
            url_relay("http://user:pass@192.168.8.32:81/mjpeg", "off"),
            "http://user:pass@192.168.8.32/relay/off",
        )
        self.assertEqual(
            url_relay("http://[::1]:81/mjpeg", "on"),
            "http://[::1]/relay/on",
        )

    def test_descarta_query_y_fragmento(self):
        self.assertEqual(
            url_relay("http://10.0.0.5/mjpeg?token=abc#frame", "on"),
            "http://10.0.0.5/relay/on",
        )

    def test_url_invalida_o_estado_desconocido(self):
        self.assertIsNone(url_relay("", "on"))
        self.assertIsNone(url_relay("no-es-una-url", "on"))
        self.assertIsNone(url_relay("http://10.0.0.5/mjpeg", "toggle"))


class AccionarRelayTest(unittest.TestCase):
    @patch("app.relay.urllib.request.urlopen")
    def test_envia_get_con_timeout(self, urlopen):
        urlopen.return_value.__enter__.return_value.status = 200

        resultado = accionar_relay("http://192.168.68.108/mjpeg", "on", timeout=0.5)

        self.assertTrue(resultado)
        args, kwargs = urlopen.call_args
        self.assertEqual(args[0], "http://192.168.68.108/relay/on")
        self.assertEqual(kwargs["timeout"], 0.5)

    @patch("app.relay.urllib.request.urlopen", side_effect=OSError("sin red"))
    def test_fallo_http_no_lanza_excepcion(self, urlopen):
        self.assertFalse(accionar_relay("http://10.0.0.5/mjpeg", "off", timeout=0.1))


if __name__ == "__main__":
    unittest.main()
