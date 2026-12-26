import pytest

import app.credentials as credentials


def test_production_key_is_required(monkeypatch, tmp_path):
    monkeypatch.setenv("AIRFLOW_ENV", "production")
    monkeypatch.delenv("AIRFLOW_ENCRYPTION_KEY", raising=False)
    monkeypatch.setattr(credentials, "KEY_FILE", tmp_path / "key")
    credentials.get_fernet.cache_clear()
    try:
        with pytest.raises(credentials.CredentialUnavailable):
            credentials.get_fernet()
        assert not (tmp_path / "key").exists()
        key = credentials.Fernet.generate_key().decode()
        monkeypatch.setenv("AIRFLOW_ENCRYPTION_KEY", key)
        assert credentials.decrypt_value(credentials.encrypt_value("secret")) == "secret"
    finally:
        credentials.get_fernet.cache_clear()
