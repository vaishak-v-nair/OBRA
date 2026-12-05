"""Future explicitly authorized diagnostics only. Importing this module starts nothing."""

import atexit
import os

from scripts.observation import ObservationWriter, ObservedASGI


def create_observed_app():
    from tests.no_generation_app import create_no_generation_app

    writer = ObservationWriter(os.environ["ORBA_OBSERVATION_DIR"])
    writer.publish("process_started")
    atexit.register(lambda: writer.publish("process_exit"))
    return ObservedASGI(create_no_generation_app(), writer)
