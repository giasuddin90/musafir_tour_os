"""ZKTeco ADMS ("push" / iclock) protocol: parse what the terminal sends, build what it expects back.

Pure functions, no database. The flow, as the F22 runs it once "Cloud server" is set on the device:

1. `GET  /iclock/cdata?SN=…&options=all` – handshake; we answer with the options below.
2. `POST /iclock/cdata?SN=…&table=ATTLOG&Stamp=…` – punches, one per line:
   `user ID <TAB> YYYY-MM-DD HH:MM:SS <TAB> state <TAB> verify <TAB> work code …`; we answer `OK: n`.
3. `GET  /iclock/getrequest?SN=…` – the device asks for commands every few seconds; we answer `OK`.
4. `POST /iclock/devicecmd?SN=…` – result of a command; we answer `OK`.

Other tables (OPERLOG with user and fingerprint data, ATTPHOTO) are acknowledged and dropped: the
system only needs punches, and fingerprint templates are biometric data we must not store.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

ATTLOG = "ATTLOG"
OK = "OK"

# Answered to the handshake. OPERLOGStamp=9999 tells the device not to send user/fingerprint
# records; Realtime=1 sends each punch as it happens; Delay is the command-poll interval (seconds).
HANDSHAKE_OPTIONS = (
    "OPERLOGStamp=9999",
    "ATTPHOTOStamp=None",
    "ErrorDelay=60",
    "Delay=30",
    "TransTimes=00:00;14:05",
    "TransInterval=1",
    "TransFlag=TransData AttLog",
    "TimeZone=6",
    "Realtime=1",
    "Encrypt=None",
)


@dataclass(frozen=True)
class RawPunch:
    """One ATTLOG line. `punched_at` is naive device-local time (Asia/Dhaka)."""

    code: str
    punched_at: dt.datetime
    state: int
    verify: int


def _small_int(text: str) -> int:
    """A state/verify column: a small non-negative number, 0 when missing or odd."""
    return int(text) if text.isdigit() and int(text) < 256 else 0


def parse_attlog(body: str) -> list[RawPunch]:
    """Punches in an ATTLOG upload; blank and malformed lines are skipped."""
    punches = []
    for line in body.splitlines():
        cells = [c.strip() for c in line.split("\t")]
        if len(cells) < 2 or not cells[0] or len(cells[0]) > 20:
            continue
        try:
            punched_at = dt.datetime.strptime(cells[1], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        state = _small_int(cells[2]) if len(cells) > 2 else 0
        verify = _small_int(cells[3]) if len(cells) > 3 else 0
        punches.append(RawPunch(cells[0], punched_at, state, verify))
    return punches


def handshake_options(serial: str, stamp: str) -> str:
    """The handshake reply. `stamp` is the last ATTLOG stamp seen, so the device only sends newer logs."""
    lines = [f"GET OPTION FROM: {serial}", f"ATTLOGStamp={stamp or 'None'}", *HANDSHAKE_OPTIONS]
    return "\n".join(lines) + "\n"
