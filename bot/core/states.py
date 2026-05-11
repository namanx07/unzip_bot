"""
Job States — centralized state constants.
No raw strings anywhere in the system.
"""

from enum import Enum


class JobState(str, Enum):
    """All possible states in the job lifecycle."""
    QUEUED = "QUEUED"
    DOWNLOADING = "DOWNLOADING"
    WAITING_PARTS = "WAITING_PARTS"
    EXTRACTING = "EXTRACTING"
    UPLOADING = "UPLOADING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    CLEANED = "CLEANED"

    @classmethod
    def active_states(cls) -> list["JobState"]:
        """States that represent an in-progress job."""
        return [
            cls.QUEUED,
            cls.DOWNLOADING,
            cls.WAITING_PARTS,
            cls.EXTRACTING,
            cls.UPLOADING,
        ]

    @classmethod
    def terminal_states(cls) -> list["JobState"]:
        """States that represent a finished job."""
        return [cls.COMPLETED, cls.FAILED, cls.CANCELLED, cls.CLEANED]

    @property
    def is_active(self) -> bool:
        return self in self.active_states()

    @property
    def is_terminal(self) -> bool:
        return self in self.terminal_states()


# Valid state transitions (from → allowed targets)
TRANSITIONS: dict[JobState, list[JobState]] = {
    JobState.QUEUED:         [JobState.DOWNLOADING, JobState.FAILED, JobState.CANCELLED],
    JobState.DOWNLOADING:    [JobState.WAITING_PARTS, JobState.EXTRACTING, JobState.FAILED, JobState.CANCELLED],
    JobState.WAITING_PARTS:  [JobState.EXTRACTING, JobState.FAILED, JobState.CANCELLED],
    JobState.EXTRACTING:     [JobState.UPLOADING, JobState.FAILED, JobState.CANCELLED],
    JobState.UPLOADING:      [JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED],
    JobState.COMPLETED:      [JobState.CLEANED],
    JobState.FAILED:         [JobState.CLEANED],
    JobState.CANCELLED:      [JobState.CLEANED],
    JobState.CLEANED:        [],
}


def validate_transition(current: JobState, target: JobState) -> bool:
    """Check if a state transition is allowed."""
    allowed = TRANSITIONS.get(current, [])
    return target in allowed
