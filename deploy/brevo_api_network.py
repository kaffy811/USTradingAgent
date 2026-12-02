"""Private setup helper: verified TLS over IPv4, with redacted API errors.

This module never reads, writes or prints keys. The interactive configuration
script supplies one in memory. No system resolver or service setting is changed.
"""
import http.client
import ipaddress
import json
import re
import socket
import ssl
import urllib.error
import urllib.request

PROBE_URL = 'https://api.brevo.com/v3/smtp/statistics/aggregatedReport?days=1'


class BrevoProbeError(RuntimeError):
    def __init__(self, details):
        self.details = details
        super().__init__(json.dumps(details))


def ipv4_connection(address, timeout=15, source_address=None):
    last_error = None
    for family, kind, protocol, _, target in socket.getaddrinfo(
        address[0], address[1], socket.AF_INET, socket.SOCK_STREAM
    ):
        connection = socket.socket(family, kind, protocol)
        try:
            connection.settimeout(timeout)
            if source_address:
                connection.bind(source_address)
            connection.connect(target)
            return connection
        except OSError as error:
            connection.close()
            last_error = error
    raise last_error or OSError('No IPv4 address available')


class IPv4HTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = ipv4_connection


class IPv4HTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self):
        super().__init__(context=ssl.create_default_context())

    def https_open(self, request):
        # The hostname remains api.brevo.com for SNI and certificate validation.
        return self.do_open(IPv4HTTPSConnection, request, context=self._context)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def make_opener():
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}), NoRedirect(), IPv4HTTPSHandler()
    )


def safe_error(status, body):
    # Inspect the response in memory; never echo a provider body, URL, key,
    # recipient or account profile. Print only fixed categories and valid IPs.
    try:
        data = json.loads(body)
        message = str(data.get('message', '')).lower()
        code = data.get('code')
    except (ValueError, AttributeError, TypeError):
        message, code = '', None
    result = {'http_status': status, 'configuration_changed': False}
    if isinstance(code, str) and code in {'unauthorized', 'permission_denied', 'forbidden', 'invalid_parameter'}:
        result['provider_code'] = code
    if 'unrecognised ip' in message or 'unrecognized ip' in message:
        result['reason'] = 'SOURCE_IP_BLOCKED'
        candidates = re.findall(r'(?:[0-9]{1,3}\.){3}[0-9]{1,3}|[0-9a-f:]{3,}', message)
        addresses = []
        for candidate in candidates:
            try:
                addresses.append(str(ipaddress.ip_address(candidate)))
            except ValueError:
                pass
        result['source_ips'] = sorted(set(addresses))
    elif 'access denied for resource' in message or 'required permission' in message:
        result['reason'] = 'RESOURCE_PERMISSION_DENIED'
    elif status == 401 and any(word in message for word in ('key not found', 'invalid api key', 'invalid authentication')):
        result['reason'] = 'KEY_REJECTED'
    elif status == 429:
        result['reason'] = 'PROVIDER_RATE_LIMITED'
    else:
        result['reason'] = 'AUTHENTICATION_REJECTED' if status in (401, 403) else 'PROVIDER_ERROR'
    return result


def verify_transactional_access(key, *, opener=None):
    if (not isinstance(key, str) or not key.startswith('xkeysib-')
            or not 32 <= len(key) <= 1024 or not key.isascii()
            or any(not 33 <= ord(char) <= 126 for char in key) or '*' in key):
        raise BrevoProbeError({'reason': 'KEY_FORMAT_INVALID', 'configuration_changed': False})
    request = urllib.request.Request(
        PROBE_URL, headers={'api-key': key, 'Accept': 'application/json'}
    )
    try:
        with (opener or make_opener()).open(request, timeout=15) as response:
            if response.status != 200:
                raise BrevoProbeError(safe_error(response.status, b''))
            # Statistics are not needed and are not read or logged. This GET
            # proves resource access, not permission to send or inbox delivery.
    except urllib.error.HTTPError as error:
        raise BrevoProbeError(safe_error(error.code, error.read(16384))) from None
    except (urllib.error.URLError, OSError):
        raise BrevoProbeError({'reason': 'NETWORK_OR_TLS_ERROR', 'configuration_changed': False}) from None
    return {'probe_status': 200, 'network_family': 'IPv4',
            'resource': 'transactional_email', 'send_permission_verified': False}
