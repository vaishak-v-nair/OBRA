"""Stage05C planning permission contract. No execution/completion states exist."""

RUN_STATES = ("created", "awaiting_executor", "pause_requested", "paused", "cancelled")
TRANSITIONS = {
    "created": {"awaiting_executor"},
    "awaiting_executor": {"pause_requested", "cancelled"},
    "pause_requested": {"paused", "cancelled"},
    "paused": {"awaiting_executor", "cancelled"},
    "cancelled": set(),
}
MAX_HUMAN_RECOVERIES = 2
HUMAN_EVENTS = (
    "approval_policy_bound",
    "approval_requested",
    "approval_granted",
    "approval_rejected",
    "approval_revoked",
    "approval_expired",
    "run_pause_requested",
    "run_paused",
    "run_resumed",
    "reconciliation_opened",
    "reconciliation_decided",
    "redispatch_authorized",
    "recovery_blocked",
)
