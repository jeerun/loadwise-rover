"""Embed the vendored display typeface and its license in portable HTML."""
import base64
import hashlib
from pathlib import Path


def display_font():
    folder = Path(__file__).resolve().parent / "vendor/barlow-condensed"
    font = (folder / "BarlowCondensed-SemiBold.ttf").read_bytes()
    if hashlib.sha256(font).hexdigest() != "7b619d14bc2327509a9ef32b0890f709626f7ecc9ff61191c2a4314c5499d2d9":
        raise ValueError("Display font differs from the pinned original")
    licence = (folder / "OFL.txt").read_text(encoding="utf-8")
    encoded = base64.b64encode(font).decode("ascii")
    return (f"/* {licence} */\n@font-face {{font-family:'Barlow Condensed';font-style:normal;"
            f"font-weight:600;font-display:swap;src:url(data:font/ttf;base64,{encoded}) format('truetype')}}")
