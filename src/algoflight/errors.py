"""Exceptions that carry a message meant for the person at the terminal."""

from __future__ import annotations


class AlgoFlightError(Exception):
    """Base class. `exit_code` is what the CLI returns when this escapes."""

    exit_code = 2


class ConfigError(AlgoFlightError):
    pass


class BuildError(AlgoFlightError):
    def __init__(self, message: str, log: str = ""):
        super().__init__(message)
        self.log = log


class CaseError(AlgoFlightError):
    pass


class StoreError(AlgoFlightError):
    pass


class ComplianceError(AlgoFlightError):
    exit_code = 3
