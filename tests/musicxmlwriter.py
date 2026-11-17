"""Test helper: small MusicXML scores as strings or .mxl archives."""
from __future__ import annotations

import io
import zipfile


def note(step: str, octave: int, dur: int, alter: int = 0, voice: str = "1", tie: str | None = None, chord: bool = False, grace: bool = False) -> str:
    alt = f"<alter>{alter}</alter>" if alter else ""
    ties = "".join(f'<tie type="{t}"/>' for t in (tie.split(",") if tie else []))
    return (
        "<note>" + ("<grace/>" if grace else "") + ("<chord/>" if chord else "")
        + f"<pitch><step>{step}</step>{alt}<octave>{octave}</octave></pitch>"
        + ("" if grace else f"<duration>{dur}</duration>") + ties + f"<voice>{voice}</voice></note>"
    )


def rest(dur: int, voice: str = "1") -> str:
    return f"<note><rest/><duration>{dur}</duration><voice>{voice}</voice></note>"


def backup(dur: int) -> str:
    return f"<backup><duration>{dur}</duration></backup>"


def attributes(divisions: int | None = None, beats: int | None = None, beat_type: int | None = None, transpose: int | None = None) -> str:
    out = "<attributes>"
    if divisions is not None:
        out += f"<divisions>{divisions}</divisions>"
    if beats is not None:
        out += f"<time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>"
    if transpose is not None:
        out += f"<transpose><chromatic>{transpose}</chromatic></transpose>"
    return out + "</attributes>"


def measure(number: str, *content: str, implicit: bool = False) -> str:
    imp = ' implicit="yes"' if implicit else ""
    return f'<measure number="{number}"{imp}>' + "".join(content) + "</measure>"


def score(parts: list[tuple[str, list[str]]]) -> str:
    """parts: (name, [measure xml, ...])."""
    plist = "".join(f'<score-part id="P{i}"><part-name>{name}</part-name></score-part>' for i, (name, _) in enumerate(parts))
    body = "".join(f'<part id="P{i}">' + "".join(ms) + "</part>" for i, (_, ms) in enumerate(parts))
    return f'<?xml version="1.0" encoding="UTF-8"?><score-partwise version="3.1"><part-list>{plist}</part-list>{body}</score-partwise>'


def mxl(xml: str, name: str = "score.xml") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("META-INF/container.xml", f'<?xml version="1.0"?><container><rootfiles><rootfile full-path="{name}"/></rootfiles></container>')
        z.writestr(name, xml)
    return buf.getvalue()
