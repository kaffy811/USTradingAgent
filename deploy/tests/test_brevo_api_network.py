import io
import json
from pathlib import Path
import socket
import ssl
import sys
import unittest
from unittest.mock import patch
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import brevo_api_network as network

KEY = 'xkeysib-' + 'offline-test-only' * 4


class BrevoConfigurationTests(unittest.TestCase):
    def test_resolves_ipv4_and_closes_failed_socket_before_retry(self):
        first, second = unittest.mock.Mock(), unittest.mock.Mock()
        first.connect.side_effect = OSError('unreachable')
        addresses = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('192.0.2.1', 443)),
                     (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('192.0.2.2', 443))]
        with patch.object(socket, 'getaddrinfo', return_value=addresses) as resolve, patch.object(socket, 'socket', side_effect=[first, second]):
            result = network.ipv4_connection(('api.brevo.com', 443), 15)
        resolve.assert_called_once_with('api.brevo.com', 443, socket.AF_INET, socket.SOCK_STREAM)
        first.close.assert_called_once()
        second.connect.assert_called_once_with(('192.0.2.2', 443))
        self.assertIs(result, second)

    def test_https_keeps_hostname_and_certificate_validation(self):
        handler = network.IPv4HTTPSHandler()
        self.assertEqual(handler._context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(handler._context.check_hostname)
        connection = network.IPv4HTTPSConnection('api.brevo.com')
        self.assertEqual(connection.host, 'api.brevo.com')
        self.assertIs(connection._create_connection, network.ipv4_connection)

    def test_never_follows_redirects_or_uses_environment_proxy(self):
        self.assertIsNone(network.NoRedirect().redirect_request(None, None, None, None, None))
        with patch.dict('os.environ', {'HTTPS_PROXY': 'https://proxy.invalid/'}):
            opener = network.make_opener()
        self.assertFalse(any(isinstance(x, network.urllib.request.ProxyHandler) and x.proxies for x in opener.handlers))

    def test_probe_uses_transactional_read_resource_without_account_permission(self):
        response = unittest.mock.MagicMock()
        response.__enter__.return_value.status = 200
        opener = unittest.mock.Mock()
        opener.open.return_value = response
        result = network.verify_transactional_access(KEY, opener=opener)
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, network.PROBE_URL)
        self.assertNotIn('/account', request.full_url)
        self.assertEqual(request.get_method(), 'GET')
        self.assertEqual(request.get_header('Api-key'), KEY)
        response.read.assert_not_called()
        self.assertFalse(result['send_permission_verified'])

    def test_ip_block_error_exposes_only_valid_network_address(self):
        body = json.dumps({'code': 'unauthorized', 'message': 'Unrecognised IP address 2001:db8::123. private ' + KEY})
        result = network.safe_error(401, body)
        self.assertEqual(result['reason'], 'SOURCE_IP_BLOCKED')
        self.assertIn('2001:db8::123', result['source_ips'])
        self.assertNotIn(KEY, json.dumps(result))

    def test_permission_denial_is_not_labelled_invalid_key(self):
        result = network.safe_error(401, json.dumps({'message': 'Access denied for resource "account". The API key does not include the required permission.'}))
        self.assertEqual(result['reason'], 'RESOURCE_PERMISSION_DENIED')

    def test_missing_key_is_classified_without_raw_provider_text(self):
        result = network.safe_error(401, json.dumps({'message': 'Key not found: ' + KEY, 'code': 'unauthorized'}))
        self.assertEqual(result['reason'], 'KEY_REJECTED')
        self.assertNotIn(KEY, json.dumps(result))

    def test_unknown_html_error_does_not_echo_body(self):
        result = network.safe_error(503, '<html>private body</html>')
        self.assertEqual(result['reason'], 'PROVIDER_ERROR')
        self.assertNotIn('private', json.dumps(result))

    def test_malformed_provider_code_does_not_crash_or_echo(self):
        result = network.safe_error(401, json.dumps({'code': ['private'], 'message': KEY}))
        self.assertEqual(result['reason'], 'AUTHENTICATION_REJECTED')
        self.assertNotIn(KEY, json.dumps(result))

    def test_rejects_masked_or_multiline_keys_before_network(self):
        for key in ('xkeysib-********', KEY + '\nInjected', 'masked…', None):
            opener = unittest.mock.Mock()
            with self.subTest(key_type=type(key).__name__), self.assertRaises(network.BrevoProbeError):
                network.verify_transactional_access(key, opener=opener)
            opener.open.assert_not_called()

    def test_http_error_is_redacted(self):
        opener = unittest.mock.Mock()
        opener.open.side_effect = urllib.error.HTTPError(network.PROBE_URL, 401, 'unauthorized', {},
            io.BytesIO(json.dumps({'message': 'Invalid API key ' + KEY, 'code': 'unauthorized'}).encode()))
        with self.assertRaises(network.BrevoProbeError) as result:
            network.verify_transactional_access(KEY, opener=opener)
        self.assertEqual(result.exception.details['reason'], 'KEY_REJECTED')
        self.assertNotIn(KEY, str(result.exception))


if __name__ == '__main__':
    unittest.main()
