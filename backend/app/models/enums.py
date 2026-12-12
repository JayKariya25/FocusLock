from enum import StrEnum


class DeviceKind(StrEnum):
    MAC_AGENT = "MAC_AGENT"
    ANDROID = "ANDROID"


class DayStatus(StrEnum):
    PENDING = "PENDING"  # opened at day reset; counter not running yet
    ACTIVE = "ACTIVE"    # started (manually or auto-start); counter running; phone locked
    MET = "MET"          # verified >= required; phone unlocked
    MISSED = "MISSED"    # closed without meeting the requirement; debt carried over


class StartSource(StrEnum):
    MANUAL = "MANUAL"
    AUTO = "AUTO"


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
    REJECTED = "REJECTED"                    # silently rejected, logged as missed
    RANG_THROUGH = "RANG_THROUGH"            # emergency contact's repeat call allowed
    EMERGENCY_SERVICE = "EMERGENCY_SERVICE"  # 112 etc.
    ALLOWED_UNLOCKED = "ALLOWED_UNLOCKED"    # phone was unlocked at the time
