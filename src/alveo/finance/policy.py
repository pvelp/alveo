"""Finance capability limits for the standalone local profile."""

from alveo.security.policy import Action

_LOCAL_OPERATIONS = frozenset(
    {
        "record",
        "transfer",
        "correct",
        "reconcile",
        "report",
        "inspect-csv",
        "import-csv",
        "export-csv",
        "schedule",
        "plan-execute",
    }
)


def finance_operation_allowed(action: Action) -> bool:
    """Check the profile ceiling before the coordinator evaluates scoped permission."""
    return action.capability == "finance" and action.operation in _LOCAL_OPERATIONS
