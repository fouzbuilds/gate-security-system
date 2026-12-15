# Copyright (c) 2026 Muhammad Ahmar. Licensed under the MIT License — see LICENSE.
"""Quick demo mode used by the notebook: fills an EMPTY system only (never overwrites real data)."""
import os

import database
import main


def test_quick_demo_only_touches_an_empty_system(admin):
    # the shared test database already holds records -> must be left alone
    assert main.bootstrap_demo().startswith("skipped")
    # an empty system gets demo data and the bundled sample video
    for f in database.list_faculty(limit=1000):
        database.delete_faculty(f["id"])
    database.set_settings({"fallback_video": "", "camera_url": ""})
    msg = main.bootstrap_demo()
    assert msg.startswith("loaded") and "test video set" in msg, msg
    assert database.find_vehicle("SAU-5341") is not None
    assert os.path.isfile(database.get_setting("fallback_video"))
    assert main.bootstrap_demo().startswith("skipped")                      # pressing it twice changes nothing
