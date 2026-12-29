"""The two front-end files the portal loads from a CDN, pinned to one version with a
Subresource Integrity hash, so a changed file on the CDN is refused by the browser.

These are dependency pins like the ones in pyproject.toml, not settings. To upgrade, change the
version in the URL and recompute the hash:
``curl -sL <url> | openssl dgst -sha384 -binary | openssl base64 -A``.
"""

from __future__ import annotations

from dataclasses import dataclass

CDN_ORIGIN = "https://cdn.jsdelivr.net"


@dataclass(frozen=True)
class Asset:
    url: str
    integrity: str


PICO_CSS = Asset(
    url=f"{CDN_ORIGIN}/npm/@picocss/pico@2.1.1/css/pico.min.css",
    integrity="sha384-L1dWfspMTHU/ApYnFiMz2QID/PlP1xCW9visvBdbEkOLkSSWsP6ZJWhPw6apiXxU",
)

HTMX_JS = Asset(
    url=f"{CDN_ORIGIN}/npm/htmx.org@2.0.4/dist/htmx.min.js",
    integrity="sha384-HGfztofotfshcF7+8n44JQL2oJmowVChPTg48S+jvZoztPfvwD79OC/LTtG6dMp+",
)
