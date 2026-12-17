"""Use JARVIS from your other devices through Tailscale Serve (https://<jetson>.<tailnet>.ts.net).

Tailscale Serve forwards those requests to 127.0.0.1:8000 and adds a `Tailscale-User-Login` header with the
Tailscale account of the person asking. JARVIS answers only the account that owns this Jetson, so other people
on (or shared into) the tailnet can't use it.
"""
import json
import os
import shutil
import subprocess


def detect() -> tuple[str | None, set[str]]:
    """(this machine's Tailscale name, Tailscale logins allowed to use JARVIS), or (None, set()) without Tailscale.
    Override with JARVIS_TAILNET_HOST and JARVIS_TAILNET_USERS (comma-separated)."""
    host = os.environ.get("JARVIS_TAILNET_HOST")
    users = {u.strip() for u in os.environ.get("JARVIS_TAILNET_USERS", "").split(",") if u.strip()}
    if host is None and shutil.which("tailscale"):
        try:
            status = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True,
                                               text=True, timeout=10).stdout)
            me = status["Self"]
            host = me["DNSName"].rstrip(".") or None
            if not users:
                login = status.get("User", {}).get(str(me["UserID"]), {}).get("LoginName")
                users = {login} if login else set()
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            host = None
    return (host or None), users
