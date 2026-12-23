"""Test launchd configuration without touching the signed-in user's job."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import call, patch

import schedule


class FourHourTests(unittest.TestCase):
    def test_calendar_and_single_label(self):
        job = plistlib.loads(plistlib.dumps(schedule.configuration("four-hour")))
        self.assertEqual(job["StartCalendarInterval"], [
            {"Hour": hour, "Minute": 0} for hour in (0, 4, 8, 12, 16, 20)
        ])
        self.assertNotIn("StartInterval", job)
        self.assertNotIn("RunAtLoad", job)
        for mode in ("fast", "daily"):
            self.assertEqual(job["Label"], schedule.configuration(mode)["Label"])
            self.assertEqual(job["ProgramArguments"], schedule.configuration(mode)["ProgramArguments"])

    def test_default_cli(self):
        with patch.object(schedule, "configure") as configure, \
                patch.object(schedule.sys, "argv", ["schedule.py"]), \
                patch.object(schedule.sys, "platform", "darwin"), \
                patch.object(schedule.os, "getuid", return_value=501):
            schedule.main()
        configure.assert_called_once_with("four-hour")

    def test_daily_migration_and_reinstall(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()), \
                patch.object(schedule, "PLIST", Path(folder) / "job.plist"), \
                patch.object(schedule, "launchctl") as launchctl, \
                patch.object(schedule, "PYTHON", Path(schedule.sys.executable)):
            daily = plistlib.dumps(schedule.configuration("daily"))
            schedule.PLIST.write_bytes(daily)
            launchctl.return_value.returncode = 1  # No legacy job.
            with patch.object(schedule, "inspect_job", return_value=(daily, True)):
                schedule.configure("four-hour")
            wanted = plistlib.dumps(schedule.configuration("four-hour"))
            self.assertEqual(schedule.PLIST.read_bytes(), wanted)
            with patch.object(schedule, "inspect_job", return_value=(wanted, True)):
                schedule.configure("four-hour")
            changes = [c for c in launchctl.call_args_list if c.args[0] in ("bootout", "bootstrap")]
            self.assertEqual(changes, [call("bootout", schedule.SERVICE),
                                       call("bootstrap", schedule.DOMAIN, str(schedule.PLIST))])
