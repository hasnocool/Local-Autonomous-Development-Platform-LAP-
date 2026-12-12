# filename: lap/errors.py

class LapError(Exception):
    """Base class for expected LAP failures."""


class SpecError(LapError):
    """A job specification is invalid."""


class WorkspaceError(LapError):
    """A workspace violates an isolation or integrity policy."""


class StateError(LapError):
    """A job state transition or database operation is invalid."""


class AdmissionError(LapError):
    """The host does not currently satisfy resource admission policy."""


class SandboxUnavailable(LapError):
    """The requested filesystem/network sandbox is not available."""


class LockError(LapError):
    """A job or the global execution slot is already held."""


class RecoveryRequired(LapError):
    """Process ownership or cleanup could not be confirmed."""
