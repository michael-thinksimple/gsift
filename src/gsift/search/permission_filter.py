"""Permission filtering for search results.

Matches user identity against indexed permissions.
Per CONTEXT.md: uses indexed permissions (fast, can be stale),
no live API verification, skips group membership expansion.
"""

from typing import Optional


def can_access_file(
    user_email: str,
    user_domain: Optional[str],
    permissions: list[dict],
) -> bool:
    """Check if user can access file based on indexed permissions.

    Matches against:
    - User's email address (type="user")
    - User's domain (type="domain") for Workspace users
    - Anyone shares (type="anyone")

    Does NOT expand groups (deferred per CONTEXT.md).

    Args:
        user_email: Authenticated user's email (lowercase for comparison)
        user_domain: User's email domain (e.g., "company.com"), or None
        permissions: List of permission dicts from indexed data

    Returns:
        True if user has access, False otherwise

    Examples:
        >>> perms = [{"type": "user", "email_address": "alice@test.com", "role": "reader"}]
        >>> can_access_file("alice@test.com", "test.com", perms)
        True

        >>> perms = [{"type": "domain", "domain": "company.com", "role": "reader"}]
        >>> can_access_file("bob@company.com", "company.com", perms)
        True
    """
    user_email_lower = user_email.lower()

    for perm in permissions:
        perm_type = perm.get("type")

        # Anyone with link
        if perm_type == "anyone":
            return True

        # Domain permission (e.g., "Anyone at company.com")
        if perm_type == "domain" and user_domain:
            perm_domain = perm.get("domain", "")
            if perm_domain.lower() == user_domain.lower():
                return True

        # User-specific permission
        if perm_type == "user":
            perm_email = perm.get("email_address", "")
            if perm_email.lower() == user_email_lower:
                return True

    return False


def extract_user_domain(email: str) -> Optional[str]:
    """Extract domain from email address.

    Args:
        email: Email address

    Returns:
        Domain part (after @), or None if invalid email
    """
    if "@" in email:
        return email.split("@")[1].lower()
    return None
