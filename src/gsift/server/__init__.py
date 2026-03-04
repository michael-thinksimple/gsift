"""HTTP server for remote gsift access.

Binds exclusively to Tailscale interface for security.
"""

from gsift.server.app import create_app, get_tailscale_ip

__all__ = ["create_app", "get_tailscale_ip"]
