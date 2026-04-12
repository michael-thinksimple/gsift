"""Tests for gsift.search.permission_filter."""

import pytest

from gsift.search.permission_filter import can_access_file, extract_user_domain


class TestCanAccessFile:
    def test_user_exact_match_grants_access(self):
        perms = [{"type": "user", "email_address": "alice@example.com", "role": "reader"}]
        assert can_access_file("alice@example.com", "example.com", perms) is True

    def test_user_no_match_denies_access(self):
        perms = [{"type": "user", "email_address": "bob@example.com", "role": "reader"}]
        assert can_access_file("alice@example.com", "example.com", perms) is False

    def test_user_match_is_case_insensitive(self):
        perms = [{"type": "user", "email_address": "Alice@Example.COM", "role": "reader"}]
        assert can_access_file("alice@example.com", "example.com", perms) is True

    def test_domain_match_grants_access(self):
        perms = [{"type": "domain", "domain": "company.com", "role": "reader"}]
        assert can_access_file("bob@company.com", "company.com", perms) is True

    def test_domain_mismatch_denies_access(self):
        perms = [{"type": "domain", "domain": "company.com", "role": "reader"}]
        assert can_access_file("bob@other.com", "other.com", perms) is False

    def test_domain_match_is_case_insensitive(self):
        perms = [{"type": "domain", "domain": "Company.COM", "role": "reader"}]
        assert can_access_file("bob@company.com", "company.com", perms) is True

    def test_anyone_grants_access_to_all(self):
        perms = [{"type": "anyone", "role": "reader"}]
        assert can_access_file("random@user.com", None, perms) is True

    def test_anyone_grants_access_without_domain(self):
        """'anyone' permission works even when user_domain is None."""
        perms = [{"type": "anyone", "role": "reader"}]
        assert can_access_file("someone@gmail.com", None, perms) is True

    def test_empty_permissions_denies_access(self):
        assert can_access_file("alice@example.com", "example.com", []) is False

    def test_domain_perm_without_user_domain_denies(self):
        """Domain permission should not match when user_domain is None."""
        perms = [{"type": "domain", "domain": "company.com", "role": "reader"}]
        assert can_access_file("bob@company.com", None, perms) is False

    def test_inherited_permission_grants_access(self):
        """Permissions inherited from parent folders should still grant access."""
        perms = [
            {
                "type": "user",
                "email_address": "alice@example.com",
                "role": "reader",
                "permissionDetails": [{"inherited": True, "inheritedFrom": "folder_id_abc"}],
            }
        ]
        assert can_access_file("alice@example.com", "example.com", perms) is True

    def test_expired_link_not_filtered_by_indexed_permissions(self):
        """can_access_file checks indexed data only — expiry is not enforced here.

        This is a known limitation: indexed permissions may include expired
        shares. The function returns True because expiry is not evaluated.
        """
        perms = [
            {
                "type": "user",
                "email_address": "alice@example.com",
                "role": "reader",
                "expirationTime": "2020-01-01T00:00:00Z",  # already expired
            }
        ]
        # Indexed data does not filter expiry — access is granted
        assert can_access_file("alice@example.com", "example.com", perms) is True

    def test_anyone_short_circuits_on_first_match(self):
        """Multiple perms — anyone perm first should short-circuit to True."""
        perms = [
            {"type": "anyone", "role": "reader"},
            {"type": "user", "email_address": "other@example.com", "role": "reader"},
        ]
        assert can_access_file("totally_different@user.com", None, perms) is True

    def test_multiple_perms_one_matches(self):
        """User should gain access if any perm matches."""
        perms = [
            {"type": "user", "email_address": "bob@example.com", "role": "reader"},
            {"type": "user", "email_address": "alice@example.com", "role": "reader"},
        ]
        assert can_access_file("alice@example.com", "example.com", perms) is True

    def test_unknown_permission_type_ignored(self):
        """Unrecognised permission types (e.g., 'group') are skipped."""
        perms = [{"type": "group", "email_address": "team@example.com", "role": "reader"}]
        assert can_access_file("alice@example.com", "example.com", perms) is False


class TestExtractUserDomain:
    def test_standard_email(self):
        assert extract_user_domain("alice@example.com") == "example.com"

    def test_domain_is_lowercased(self):
        assert extract_user_domain("alice@EXAMPLE.COM") == "example.com"

    def test_subdomain_preserved(self):
        assert extract_user_domain("user@mail.company.co.uk") == "mail.company.co.uk"

    def test_no_at_sign_returns_none(self):
        assert extract_user_domain("notanemail") is None

    def test_empty_string_returns_none(self):
        assert extract_user_domain("") is None

    def test_gmail_address(self):
        assert extract_user_domain("user@gmail.com") == "gmail.com"
