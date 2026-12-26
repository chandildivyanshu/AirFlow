import csv
import io
import os
import subprocess
import time
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal
from app.models import ProviderCredential, new_id
from app.providers import PROVIDERS

KEY_FILE = Path(__file__).resolve().parents[1] / ".secrets" / "fernet.key"


class CredentialUnavailable(Exception):
    def __init__(self) -> None:
        super().__init__("The selected provider credential is unavailable.")


def _protect_windows_directory(directory: Path) -> None:
    system32 = Path(os.environ["SystemRoot"]) / "System32"
    identity = subprocess.run(
        [str(system32 / "whoami.exe"), "/user", "/fo", "csv", "/nh"],
        check=True,
        capture_output=True,
        text=True,
    )
    sid = next(csv.reader(io.StringIO(identity.stdout)))[1]
    if not sid.startswith("S-1-"):
        raise CredentialUnavailable()
    subprocess.run(
        [
            str(system32 / "icacls.exe"),
            str(directory),
            "/inheritance:r",
            "/grant:r",
            f"*{sid}:(OI)(CI)F",
        ],
        check=True,
        capture_output=True,
    )


@lru_cache
def get_fernet() -> Fernet:
    """Use the configured key, or create a protected key for local development."""
    try:
        configured_key = os.environ.get("AIRFLOW_ENCRYPTION_KEY")
        if configured_key is not None:
            return Fernet(configured_key.encode())
        if os.environ.get("AIRFLOW_ENV", "local").lower() not in {"local", "development", "test"}:
            raise CredentialUnavailable()
        directory = KEY_FILE.parent
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name == "nt":
            _protect_windows_directory(directory)
        else:
            directory.chmod(0o700)
        try:
            descriptor = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(descriptor, "wb") as key_file:
                key_file.write(Fernet.generate_key())
                key_file.flush()
                os.fsync(key_file.fileno())
        # Another process may have created the file just before writing it.
        for _ in range(20):
            key = KEY_FILE.read_bytes()
            if key:
                break
            time.sleep(0.05)
        if os.name != "nt":
            KEY_FILE.chmod(0o600)
        return Fernet(key)
    except (OSError, ValueError, subprocess.SubprocessError, KeyError, StopIteration) as exc:
        raise CredentialUnavailable() from exc


def encrypt_value(value: str) -> str:
    return get_fernet().encrypt(value.encode()).decode()


def decrypt_value(value: str) -> str:
    try:
        return get_fernet().decrypt(value.encode()).decode()
    except (InvalidToken, UnicodeError) as exc:
        raise CredentialUnavailable() from exc


def environment_key(provider: str) -> str | None:
    spec = PROVIDERS.get(provider)
    if spec is None:
        return None
    secret = getattr(get_settings(), spec.env_var.lower(), None)
    if secret is None:
        return None
    return secret.get_secret_value().strip() or None


def find_credential(
    session: Session, workspace_id: str, provider: str
) -> ProviderCredential | None:
    return session.scalar(
        select(ProviderCredential).where(
            ProviderCredential.workspace_id == workspace_id,
            ProviderCredential.provider == provider,
        )
    )


def credential_reference(session: Session, workspace_id: str, provider: str) -> str | None:
    credential = find_credential(session, workspace_id, provider)
    if credential is not None:
        return f"workspace:{credential.id}"
    return "environment" if environment_key(provider) else None


def credential_source(session: Session, workspace_id: str, provider: str) -> str:
    reference = credential_reference(session, workspace_id, provider)
    if reference is None:
        return "none"
    return "environment" if reference == "environment" else "workspace"


def set_credential(session: Session, workspace_id: str, provider: str, key: str) -> None:
    encrypted = get_fernet().encrypt(key.encode()).decode()
    credential = find_credential(session, workspace_id, provider)
    if credential is None:
        session.add(
            ProviderCredential(
                id=new_id(), workspace_id=workspace_id, provider=provider, ciphertext=encrypted
            )
        )
    else:
        # Rotations invalidate references pinned to the previous key.
        credential.id = new_id()
        credential.ciphertext = encrypted


def resolve_credential(provider: str, workspace_id: str, credential_ref: str) -> str:
    if provider not in PROVIDERS:
        raise CredentialUnavailable()
    if credential_ref == "environment":
        key = environment_key(provider)
        if key:
            return key
        raise CredentialUnavailable()
    if not credential_ref.startswith("workspace:"):
        raise CredentialUnavailable()
    with SessionLocal() as session:
        credential = find_credential(session, workspace_id, provider)
        if credential is None or credential_ref != f"workspace:{credential.id}":
            raise CredentialUnavailable()
        try:
            return get_fernet().decrypt(credential.ciphertext.encode()).decode()
        except (InvalidToken, UnicodeError) as exc:
            raise CredentialUnavailable() from exc
