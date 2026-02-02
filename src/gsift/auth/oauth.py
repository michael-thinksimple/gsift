"""OAuth authentication manager for user identity."""

from pathlib import Path
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from gsift.core.config import get_data_dir

# OAuth scopes - only need identity, not Drive access (use indexed permissions)
OAUTH_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
]


class OAuthManager:
    """Manage OAuth credentials per profile.

    Handles:
    - Token storage in profile data directory
    - Browser-based login flow via InstalledAppFlow
    - Automatic token refresh when expired
    - User identity extraction via userinfo API
    """

    def __init__(self, profile: str, client_secrets_path: Optional[Path] = None):
        """Initialize OAuth manager.

        Args:
            profile: Profile name for token storage isolation
            client_secrets_path: Path to client_secret.json (optional - can be set later)
        """
        self.profile = profile
        self.client_secrets_path = client_secrets_path
        self._credentials: Optional[Credentials] = None

    @property
    def token_path(self) -> Path:
        """Get token file path for this profile."""
        return get_data_dir(self.profile) / "oauth_token.json"

    def get_credentials(self) -> Optional[Credentials]:
        """Load existing credentials, refreshing if needed.

        Returns:
            Valid credentials if available, None otherwise.
        """
        if self._credentials and self._credentials.valid:
            return self._credentials

        if self.token_path.exists():
            try:
                self._credentials = Credentials.from_authorized_user_file(
                    str(self.token_path), OAUTH_SCOPES
                )

                # Refresh if expired but has refresh token
                if self._credentials.expired and self._credentials.refresh_token:
                    self._credentials.refresh(Request())
                    self._save_credentials()

                if self._credentials.valid:
                    return self._credentials
            except Exception:
                # Invalid token file, will need to re-login
                pass

        return None

    def login(self) -> Credentials:
        """Initiate OAuth login flow via browser.

        Returns:
            Valid credentials after successful authentication.

        Raises:
            FileNotFoundError: If client_secrets_path not set or file missing.
            Exception: If OAuth flow fails.
        """
        if not self.client_secrets_path:
            raise FileNotFoundError(
                "OAuth client secrets path not configured. "
                "Set oauth_client_secret in profile config."
            )

        if not self.client_secrets_path.exists():
            raise FileNotFoundError(
                f"OAuth client secrets file not found: {self.client_secrets_path}"
            )

        flow = InstalledAppFlow.from_client_secrets_file(
            str(self.client_secrets_path),
            scopes=OAUTH_SCOPES,
        )

        self._credentials = flow.run_local_server(
            host="localhost",
            port=8080,
            authorization_prompt_message="Opening browser for authentication...",
            success_message="Authentication successful. You may close this window.",
            open_browser=True,
        )

        self._save_credentials()
        return self._credentials

    def logout(self) -> None:
        """Remove stored credentials."""
        if self.token_path.exists():
            self.token_path.unlink()
        self._credentials = None

    def _save_credentials(self) -> None:
        """Persist credentials to disk."""
        if self._credentials:
            self.token_path.parent.mkdir(parents=True, exist_ok=True)
            self.token_path.write_text(self._credentials.to_json())

    def get_user_email(self) -> Optional[str]:
        """Get authenticated user's email address.

        Returns:
            Email address if authenticated, None otherwise.
        """
        creds = self.get_credentials()
        if not creds:
            return None

        try:
            service = build("oauth2", "v2", credentials=creds)
            user_info = service.userinfo().get().execute()
            return user_info.get("email")
        except Exception:
            return None

    def get_user_identity(self) -> Optional[dict]:
        """Get full user identity information.

        Returns:
            Dict with email, name, domain (for Workspace users), or None.
        """
        creds = self.get_credentials()
        if not creds:
            return None

        try:
            service = build("oauth2", "v2", credentials=creds)
            user_info = service.userinfo().get().execute()

            email = user_info.get("email", "")
            domain = email.split("@")[1] if "@" in email else None

            return {
                "email": email,
                "name": user_info.get("name"),
                "domain": domain,
            }
        except Exception:
            return None

    @property
    def is_authenticated(self) -> bool:
        """Check if user is currently authenticated."""
        creds = self.get_credentials()
        return creds is not None and creds.valid
