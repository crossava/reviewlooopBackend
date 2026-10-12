from enum import StrEnum


class CampaignMode(StrEnum):
    EXPERT = "expert"
    P2P = "p2p"


class CampaignStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    FINISHED = "finished"


class Role(StrEnum):
    ORGANIZER = "organizer"
    EXPERT = "expert"
    STUDENT = "student"


class AssignmentStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class FeedbackKind(StrEnum):
    TEXT = "text"
    VOICE = "voice"


class WorkKind(StrEnum):
    URL = "url"
    FILE = "file"
