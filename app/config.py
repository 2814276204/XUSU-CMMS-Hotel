import os
from dataclasses import dataclass


def _as_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "")
    jwt_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
    ldap_enabled: bool = _as_bool("LDAP_ENABLED")
    ldap_url: str = os.getenv("LDAP_URL", "")
    ldap_starttls: bool = _as_bool("LDAP_STARTTLS")
    ldap_base_dn: str = os.getenv("LDAP_BASE_DN", "")
    ldap_manager_dn: str = os.getenv("LDAP_MANAGER_DN", "")
    ldap_manager_password: str = os.getenv("LDAP_MANAGER_PASSWORD", "")
    ldap_search_bases: str = os.getenv("LDAP_USER_SEARCH_BASES", "")
    ldap_search_filter: str = os.getenv(
        "LDAP_USER_SEARCH_FILTER",
        "(&(objectClass=mailUser)(mail={username}))",
    )
    ldap_attr_email: str = os.getenv("LDAP_ATTR_EMAIL", "mail")
    ldap_attr_username: str = os.getenv("LDAP_ATTR_USERNAME", "mail")
    ldap_attr_display_name: str = os.getenv("LDAP_ATTR_DISPLAY_NAME", "cn")
    ldap_attr_first_name: str = os.getenv("LDAP_ATTR_FIRST_NAME", "givenName")
    ldap_attr_last_name: str = os.getenv("LDAP_ATTR_LAST_NAME", "sn")
    ldap_ca_cert_file: str = os.getenv("LDAP_CA_CERT_FILE", "")
    upload_dir: str = os.getenv("UPLOAD_DIR", "/data/uploads")
    max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
    max_branding_bytes: int = int(os.getenv("MAX_BRANDING_BYTES", str(2 * 1024 * 1024)))
    auto_close_hours: int = int(os.getenv("AUTO_CLOSE_HOURS", "24"))
    login_rate_limit: int = int(os.getenv("LOGIN_RATE_LIMIT", "10"))
    login_rate_window_seconds: int = int(os.getenv("LOGIN_RATE_WINDOW_SECONDS", "300"))
    smtp_enabled: bool = _as_bool("SMTP_ENABLED")
    smtp_host: str = os.getenv("SMTP_HOST", "")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_username: str = os.getenv("SMTP_USERNAME", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_from: str = os.getenv("SMTP_FROM", "")
    smtp_use_tls: bool = _as_bool("SMTP_USE_TLS", True)
    smtp_use_ssl: bool = _as_bool("SMTP_USE_SSL")


settings = Settings()

