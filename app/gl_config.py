"""Load the GL account map: which general ledger accounts each security group posts to.

The real map is private (it describes GUASFCU's books and holdings), so it lives in
config/gl_accounts.json, which git ignores. The repo only holds a fictional example.
"""

import json
import os
from pathlib import Path

CONFIG_DIR = Path(__file__).parent.parent / "config"
EXAMPLE_CONFIG = CONFIG_DIR / "gl_accounts.example.json"
PRIVATE_CONFIG = CONFIG_DIR / "gl_accounts.json"


def load_gl_config(path=None):
    """Use the given path, else GL_CONFIG_PATH from .env, else the private map, else the example."""
    path = path or os.getenv("GL_CONFIG_PATH") or (PRIVATE_CONFIG if PRIVATE_CONFIG.exists() else EXAMPLE_CONFIG)
    return json.loads(Path(path).read_text())


def class_of(group, config):
    """The accounting class a security group belongs to, e.g. 'MBS - Fixed Rate' -> 'Pass-Thrus'."""
    for name, accounts in config["classes"].items():
        if group in accounts["groups"]:
            return name
    return None
