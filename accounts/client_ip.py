"""The visitor's own address, for counting attempts per visitor.

On a host that puts a proxy in front of the shop (Render, Railway, nginx), the
connection always comes from the proxy, so every visitor would share one
address and one stranger could lock everybody out. CLIENT_IP_HEADER names the
header in which that proxy passes the real address on.
"""

import ipaddress

from django.conf import settings


def client_ip(request):
    """The address to count attempts against, as text."""
    connection = request.META.get('REMOTE_ADDR', '')
    header = settings.CLIENT_IP_HEADER
    # A visitor can send the header too, and proxies add to the end of what they
    # receive. So in a list only the last entry was written by our own proxy.
    passed_on = request.headers.get(header, '').rsplit(',', 1)[-1].strip() if header else ''
    try:
        address = ipaddress.ip_address(passed_on or connection)
    except ValueError:
        return connection or 'unknown'
    if address.version == 6:
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        # One connection is handed 2**64 IPv6 addresses, so count the whole block.
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)
