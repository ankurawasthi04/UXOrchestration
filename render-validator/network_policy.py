"""Narrow network policy for rendering Standard-mode presentation dependencies."""
import ipaddress
from urllib.parse import urlsplit


ALLOWED_EXTERNAL_TYPES = {'stylesheet', 'script', 'image', 'font'}


def external_asset_request(url, resource_type, method):
    if method != 'GET' or resource_type not in ALLOWED_EXTERNAL_TYPES:
        return False
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        return False
    host = parsed.hostname.rstrip('.').lower()
    if host == 'localhost' or host.endswith(('.localhost', '.local', '.internal', '.test')) or '.' not in host:
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        # Main performs a DNS check before the browser is allowed to continue.
        return True
