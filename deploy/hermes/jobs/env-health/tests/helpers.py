"""Loads envhealth.py by path for the offline unit tests (standard library only)."""
import importlib.util, os

JOBDIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("envhealth", os.path.join(JOBDIR, "envhealth.py"))
envhealth = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(envhealth)
