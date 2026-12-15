"""systemd shows WatchdogUSec=0 for a service that never started (seen on a Steam Deck)."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "py_modules"))
from coresense.control import DEFAULTS
from coresense.session import Session, configured_watchdog


class WatchdogCheckTests(unittest.TestCase):
    def test_shipped_unit_has_a_watchdog(self):
        self.assertTrue(configured_watchdog((ROOT / "systemd/coresense-fan.service").read_text()))

    def test_missing_zero_or_misplaced_watchdog(self):
        for text in ("[Service]\nType=notify\n", "[Service]\nWatchdogSec=0\n",
                     "[Service]\nWatchdogSec=infinity\n", "[Unit]\nWatchdogSec=12s\n[Service]\n",
                     "[Service]\nWatchdogSec=12s\nWatchdogSec=\n"):
            with self.subTest(text=text):
                self.assertFalse(configured_watchdog(text))

    def tick(self, watchdog):
        session = Session(ROOT)
        session.key, session.started = "abc", 5
        status = {"session": "abc", "time": 6, "floor": 3000}
        with patch("coresense.session.boot", return_value=7), \
             patch("coresense.session.receipt", return_value=status), \
             patch("coresense.session.prop", return_value=watchdog) as prop, \
             patch.object(session, "heartbeat"):
            result = session.tick(dict(DEFAULTS))
            session.tick(dict(DEFAULTS))
            self.assertEqual(prop.call_count, 1)  # checked once, at confirmation
        return session, result

    def test_log_hides_routine_recovery_checks(self):
        from coresense.platform_control import interesting
        lines = [
            "Dec 14 21:18:25 steamdeck systemd[1]: Starting Return fan ownership to SteamOS after CoreSense...",
            "Dec 14 21:18:25 steamdeck systemd[1]: coresense-restore.service: Deactivated successfully.",
            "Dec 14 21:18:25 steamdeck systemd[1]: Finished Return fan ownership to SteamOS after CoreSense.",
            "Dec 14 21:18:30 steamdeck python3[9]: RuntimeError: Sesión terminada",
            "Dec 14 21:18:31 steamdeck systemd[1]: Started Jupiter fan control.",
        ]
        self.assertEqual(interesting(lines), lines[3:])

    def test_live_watchdog_is_checked_once_the_agent_answers(self):
        session, result = self.tick("12s")
        self.assertTrue(session.confirmed)
        self.assertEqual(result["floor"], 3000)
        with self.assertRaisesRegex(RuntimeError, "watchdog"):
            self.tick("0")
