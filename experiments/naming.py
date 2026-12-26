"""The task module of the demo: the naming game of study G7. studies/g7 is frozen, so this file loads studies/g7/naming.py
under the name naming. The code digest then covers that file, as with PYTHONPATH=studies/g7."""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location('naming', Path(__file__).resolve().parents[1] / 'studies/g7/naming.py')
sys.modules['naming'] = module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
