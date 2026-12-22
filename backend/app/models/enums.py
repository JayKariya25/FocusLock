from enum import StrEnum


class DeviceKind(StrEnum):
    MAC_AGENT = "MAC_AGENT"
    ANDROID = "ANDROID"


class DayStatus(StrEnum):
    PENDING = "PENDING"  # opened at day reset; counter not running yet
    ACTIVE = "ACTIVE"    # started (Start Day or a scheduled start); counter running; phone locked
    MET = "MET"          # verified >= required; phone unlocked
    MISSED = "MISSED"    # closed without meeting the requirement; debt carried over


class StartSource(StrEnum):
    MANUAL = "MANUAL"        # Start Day pressed on the dashboard
    SCHEDULED = "SCHEDULED"  # a start time set on the dashboard for that one day
    AUTO = "AUTO"            # historical only: the daily auto-start removed before Phase 8


class RuleKind(StrEnum):
    APP = "APP"          # macOS bundle id, e.g. com.microsoft.VSCode
    DOMAIN = "DOMAIN"    # e.g. leetcode.com (also matches subdomains)


class RuleAction(StrEnum):
    ALLOW = "ALLOW"
    BLOCK = "BLOCK"      # block always wins over allow


class UnlockType(StrEnum):
    TARGET_MET = "TARGET_MET"
    EMERGENCY = "EMERGENCY"
    FAILSAFE = "FAILSAFE"


class CallDirection(StrEnum):
    INCOMING = "INCOMING"
    OUTGOING = "OUTGOING"


class CallOutcome(StrEnum):
    """What happened to a call while the phone was locked (calls aren't logged otherwise).

    REJECTED: incoming silenced and shown as missed, or outgoing cancelled.
    RANG_THROUGH: incoming repeat call from a contact, or outgoing call to a contact.
    """

    REJECTED = "REJECTED"
    RANG_THROUGH = "RANG_THROUGH"
    EMERGENCY_SERVICE = "EMERGENCY_SERVICE"  # 112 etc., always allowed
    ALLOWED_UNLOCKED = "ALLOWED_UNLOCKED"    # reserved: the phone app doesn't log unlocked calls
