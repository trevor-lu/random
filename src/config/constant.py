import os
from pathlib import Path

_scritp_path = Path(os.path.abspath(__file__))
ROOT_PATH = _scritp_path.parent.parent.parent