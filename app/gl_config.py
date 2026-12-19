"""The GL account map: which general ledger accounts each security group posts to.

The real map is private (it describes GUASFCU's books and holdings), so it lives in
config/gl_accounts.json, which git ignores. The repo only holds a fictional example.
"""

import json
import os
import re
from pathlib import Path

CONFIG_DIR = Path(__file__).parent.parent / "config"
EXAMPLE_CONFIG = CONFIG_DIR / "gl_accounts.example.json"
PRIVATE_CONFIG = CONFIG_DIR / "gl_accounts.json"

# The accounts every asset class needs
ACCOUNT_NAMES = ["book_value", "interest_receivable", "interest_income", "amortization", "unrealized_asset",
                 "unrealized_equity"]


class ConfigError(ValueError):
    """The account map can't be changed as asked. The message is shown to the user."""


def private_path():
    """Where the real map belongs: GL_CONFIG_PATH from .env, else the config folder."""
    return Path(os.getenv("GL_CONFIG_PATH") or PRIVATE_CONFIG)


def config_path():
    """The real map if there is one, else the example."""
    return private_path() if private_path().exists() else EXAMPLE_CONFIG


def load_gl_config(path=None):
    """Read the account map."""
    return json.loads(Path(path or config_path()).read_text())


def save_gl_config(config):
    """Write the account map back to where it came from."""
    if config.get("example"):
        raise ConfigError("These are example accounts, so they can't be changed. Add your GL account map first.")
    try:
        private_path().parent.mkdir(parents=True, exist_ok=True)
        private_path().write_text(json.dumps(config, indent=2) + "\n")
    except OSError as error:
        raise ConfigError("The account map can't be changed on this computer or server.") from error


def import_gl_config(content):
    """Check an account map someone was given, as bytes, and save it as this computer's map."""
    try:
        config = json.loads(content)
        accounts = [config["settlement"], config["write_off"]]
        for gl in config["classes"].values():
            accounts += [gl[name] for name in ACCOUNT_NAMES]
            assert gl["groups"]
        for cd in config["cds"].values():
            accounts += [cd["principal"], cd["interest"]]
            assert cd["name"]
        assert config["cd_group"] and all(account.isdigit() for account in accounts)
    except (ValueError, KeyError, TypeError, AttributeError, AssertionError) as error:
        raise ConfigError("That is not a GL account map. Choose the gl_accounts.json file you were given.") from error
    save_gl_config(config)


def add_cd(cusip, name, principal, interest):
    """Add a CD's two GL accounts to the map, or change them if the CD is already there."""
    cusip, name, principal, interest = (text.strip() for text in (cusip.upper(), name, principal, interest))
    config = load_gl_config()
    if not re.fullmatch(r"[0-9A-Z]{8}\d", cusip):
        raise ConfigError("A CUSIP has 9 letters and numbers, and ends in a number.")
    if not name:
        raise ConfigError("Give the CD a name, such as the bank's name.")
    if not (principal.isdigit() and interest.isdigit()) or principal == interest:
        raise ConfigError("Enter two different GL accounts, using numbers only.")
    for account in (principal, interest):
        owner = owner_of(account, config, ignore=cusip)
        if owner:
            raise ConfigError(f"GL {account} already belongs to {owner}. If that CD has matured and both of its "
                              "accounts are at zero, remove it first.")
    config["cds"][cusip] = {"name": name, "principal": principal, "interest": interest}
    save_gl_config(config)


def remove_cd(cusip):
    """Take a CD out of the map. Returns what was removed, or None if it wasn't there."""
    config = load_gl_config()
    removed = config["cds"].pop(cusip, None)
    save_gl_config(config)
    return removed


def owner_of(account, config, ignore=None):
    """Who already uses a GL account: a CD's name, an asset class, or None."""
    for cusip, cd in config["cds"].items():
        if cusip != ignore and account in (cd["principal"], cd["interest"]):
            return cd["name"]
    for name, accounts in config["classes"].items():
        if account in accounts.values():
            return name
    return "the settlement or write-off account" if account in (config["settlement"], config["write_off"]) else None


def class_of(group, config):
    """The accounting class a security group belongs to, e.g. 'MBS - Fixed Rate' -> 'Pass-Thrus'."""
    for name, accounts in config["classes"].items():
        if group in accounts["groups"]:
            return name
    return None
