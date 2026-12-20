import unittest
from unittest import mock

import gdrive_gui


def make_core(*statuses):
    core = gdrive_gui.Core.__new__(gdrive_gui.Core)
    core.items = {str(n): {"id": str(n), "title": "v", "note": "", "status": s} for n, s in enumerate(statuses)}
    core.window, core.tray = mock.Mock(), mock.Mock()
    core.in_background = core.background_failed = core.quitting = False
    core.shutdown = mock.Mock()
    return core


class BackgroundTests(unittest.TestCase):
    def test_closing_with_active_download_keeps_running(self):
        core = make_core("active")
        self.assertIs(core.on_closing(), False)
        core.window.hide.assert_called_once()
        core.shutdown.assert_not_called()

    def test_closing_when_idle_shuts_down(self):
        core = make_core("done", "failed")
        self.assertIsNot(core.on_closing(), False)
        core.shutdown.assert_called_once()

    def test_explicit_quit_is_not_blocked_by_downloads(self):
        core = make_core("active")
        core.quit()
        self.assertIsNot(core.on_closing(), False)
        core.shutdown.assert_called_once()

    def finish(self, core, item_id, status):
        core.items[item_id]["status"] = status
        with mock.patch("gdrive_gui.threading.Timer") as timer:
            core.background_item_done(item_id)
        return timer.called

    def test_exits_only_after_last_download(self):
        core = make_core("active", "queued")
        core.on_closing()
        self.assertFalse(self.finish(core, "0", "done"))
        core.exit_if_idle()
        core.window.destroy.assert_not_called()
        self.assertTrue(self.finish(core, "1", "done"))
        core.exit_if_idle()
        core.window.destroy.assert_called_once()

    def test_failure_keeps_app_open(self):
        core = make_core("active")
        core.on_closing()
        self.finish(core, "0", "failed")
        core.exit_if_idle()
        core.window.destroy.assert_not_called()

    def test_reopened_window_is_not_closed(self):
        core = make_core("active")
        core.on_closing()
        self.finish(core, "0", "done")
        core.leave_background()
        core.exit_if_idle()
        core.window.destroy.assert_not_called()


if __name__ == "__main__":
    unittest.main()
