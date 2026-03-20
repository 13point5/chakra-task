from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple


class Backend(ABC):
    @abstractmethod
    def query(self, query: dict[str, Any]) -> Any:
        """Execute a database query.

        Args:
            query: A dict with 'collection' and 'filter' keys, e.g.
                    {"collection": "emails", "filter": {"_id": "email-1"}}

        Returns:
            List of matching documents (or single document if applicable)
        """
        pass


# =============================================================================
# Helper Functions
# =============================================================================


def _get_emails_from_backend(backend: Backend) -> List[Dict[str, Any]]:
    """Get all emails from backend."""
    result = backend.query({"collection": "emails", "filter": {}})
    if isinstance(result, list):
        return result
    return []


def _get_contacts_from_backend(backend: Backend) -> List[Dict[str, Any]]:
    """Get all contacts from backend."""
    result = backend.query({"collection": "contacts", "filter": {}})
    if isinstance(result, list):
        return result
    return []


def _get_templates_from_backend(backend: Backend) -> List[Dict[str, Any]]:
    """Get all templates from backend."""
    result = backend.query({"collection": "templates", "filter": {}})
    if isinstance(result, list):
        return result
    return []


def _get_labels_from_backend(backend: Backend) -> List[Dict[str, Any]]:
    """Get all labels from backend."""
    result = backend.query({"collection": "labels", "filter": {}})
    if isinstance(result, list):
        return result
    return []


def _get_accounts_from_backend(backend: Backend) -> List[Dict[str, Any]]:
    """Get all accounts from backend."""
    result = backend.query({"collection": "accounts", "filter": {}})
    if isinstance(result, list):
        return result
    return []


# =============================================================================
# Email Lookup
# =============================================================================


def _find_emails_by_subject(
    all_emails: List[Dict[str, Any]], subject_pattern: str
) -> List[Dict[str, Any]]:
    """Find emails matching subject pattern (case-insensitive).

    Prioritizes exact matches, then falls back to substring matches where
    the search pattern is contained in the email subject.
    """
    subject_lower = subject_pattern.lower()

    # First, try exact match
    exact_matches = [e for e in all_emails if e.get("subject", "").lower() == subject_lower]
    if exact_matches:
        return exact_matches

    # Fall back to substring match (search pattern in email subject)
    return [e for e in all_emails if subject_lower in e.get("subject", "").lower()]


def _find_email_by_subject(
    all_emails: List[Dict[str, Any]], subject_pattern: str
) -> Optional[Dict[str, Any]]:
    """Find a single email by subject pattern (case-insensitive, flexible matching)."""
    emails = _find_emails_by_subject(all_emails, subject_pattern)
    return emails[0] if emails else None


# =============================================================================
# Template Lookup
# =============================================================================


def _find_template_by_name(
    all_templates: List[Dict[str, Any]], name: str
) -> Optional[Dict[str, Any]]:
    """Find a template by name (case-insensitive, flexible matching)."""
    name_lower = name.lower()

    # Exact match first
    for t in all_templates:
        if t.get("name", "").lower() == name_lower:
            return t

    # Substring fallback
    for t in all_templates:
        if name_lower in t.get("name", "").lower():
            return t

    return None


# =============================================================================
# Label Lookup
# =============================================================================


def _find_label_by_name(
    all_labels: List[Dict[str, Any]], name: str
) -> Optional[Dict[str, Any]]:
    """Find a label by name (case-insensitive, flexible matching)."""
    name_lower = name.lower()

    # Exact match first
    for l in all_labels:
        if l.get("name", "").lower() == name_lower:
            return l

    # Substring fallback
    for l in all_labels:
        if name_lower in l.get("name", "").lower():
            return l

    return None


# =============================================================================
# Contact Lookup
# =============================================================================


def _find_contacts_by_group(
    all_contacts: List[Dict[str, Any]], group: str
) -> List[Dict[str, Any]]:
    """Find all contacts in a specific group (case-insensitive)."""
    group_lower = group.lower()
    return [c for c in all_contacts if c.get("group", "").lower() == group_lower]


# =============================================================================
# Account Lookup
# =============================================================================


def _find_account_by_email(
    all_accounts: List[Dict[str, Any]], email: str
) -> Optional[Dict[str, Any]]:
    """Find an account by email address (case-insensitive)."""
    email_lower = email.lower()

    for a in all_accounts:
        if a.get("email", "").lower() == email_lower:
            return a

    return None


# =============================================================================
# Property Checks
# =============================================================================


def _check_email_has_recipient(email: Dict[str, Any], recipient_email: str) -> bool:
    """Check if an email has a specific recipient in the 'to' field (case-insensitive)."""
    to_list = email.get("to", [])
    if not isinstance(to_list, list):
        return False
    recipient_lower = recipient_email.lower()
    return any(r.lower() == recipient_lower for r in to_list if isinstance(r, str))


def _check_email_has_cc(email: Dict[str, Any], cc_email: str) -> bool:
    """Check if an email has a specific CC recipient (case-insensitive)."""
    cc_list = email.get("cc", [])
    if not isinstance(cc_list, list):
        return False
    cc_lower = cc_email.lower()
    return any(c.lower() == cc_lower for c in cc_list if isinstance(c, str))


def _check_email_status(email: Dict[str, Any], status: str) -> bool:
    """Check if an email has a specific status (case-insensitive)."""
    return email.get("status", "").lower() == status.lower()


def _check_email_has_label(
    email: Dict[str, Any], all_labels: List[Dict[str, Any]], label_name: str
) -> bool:
    """Check if an email has a specific label by name (case-insensitive)."""
    label = _find_label_by_name(all_labels, label_name)
    if not label:
        return False
    label_id = label.get("_id")
    label_ids = email.get("labelIds", [])
    if not isinstance(label_ids, list):
        return False
    return label_id in label_ids


# =============================================================================
# Validation
# =============================================================================


def _validate_email_recipients(
    email: Dict[str, Any], expected_emails: List[str]
) -> Tuple[bool, Optional[str], List[str]]:
    """Validate that an email has all expected recipients in the 'to' field.

    Returns:
        (success, error_message, found_recipients)
    """
    found = []
    missing = []

    for expected in expected_emails:
        if _check_email_has_recipient(email, expected):
            found.append(expected)
        else:
            missing.append(expected)

    if missing:
        return (
            False,
            f"Missing recipients: {', '.join(missing)}",
            found,
        )

    return True, None, found


def _validate_email_cc(
    email: Dict[str, Any], expected_emails: List[str]
) -> Tuple[bool, Optional[str], List[str]]:
    """Validate that an email has all expected CC recipients.

    Returns:
        (success, error_message, found_cc)
    """
    found = []
    missing = []

    for expected in expected_emails:
        if _check_email_has_cc(email, expected):
            found.append(expected)
        else:
            missing.append(expected)

    if missing:
        return (
            False,
            f"Missing CC recipients: {', '.join(missing)}",
            found,
        )

    return True, None, found


# =============================================================================
# Status Helpers
# =============================================================================

EMAIL_STATUSES = ["draft", "sent"]
