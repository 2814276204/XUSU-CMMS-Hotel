import logging
import ssl
from urllib.parse import urlparse

from ldap3 import Connection, NONE, Server, Tls
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars

from app.config import settings

logger = logging.getLogger(__name__)


class LDAPUnavailable(Exception):
    pass


def _server() -> Server:
    parsed = urlparse(settings.ldap_url)
    if parsed.scheme not in {"ldap", "ldaps"} or not parsed.hostname:
        raise LDAPUnavailable("LDAP_URL must be an ldap:// or ldaps:// URL")
    use_ssl = parsed.scheme == "ldaps"
    if not use_ssl and not settings.ldap_starttls:
        raise LDAPUnavailable("LDAP requires LDAPS or StartTLS")
    tls = Tls(
        validate=ssl.CERT_REQUIRED,
        ca_certs_file=settings.ldap_ca_cert_file or None,
    )
    return Server(
        parsed.hostname,
        port=parsed.port or (636 if use_ssl else 389),
        use_ssl=use_ssl,
        tls=tls,
        get_info=NONE,
        connect_timeout=5,
    )


def _bind(user: str, password: str, *, allow_invalid: bool) -> Connection | None:
    use_ssl = urlparse(settings.ldap_url).scheme == "ldaps"
    connection = Connection(
        _server(),
        user=user,
        password=password,
        auto_bind=False,
        receive_timeout=5,
    )
    try:
        connection.open()
        if settings.ldap_starttls and not use_ssl:
            if not connection.start_tls():
                raise LDAPUnavailable("LDAP StartTLS failed")
        if not connection.bind():
            result_code = connection.result.get("result")
            connection.unbind()
            if allow_invalid and result_code == 49:
                return None
            raise LDAPUnavailable("LDAP bind failed")
    except LDAPException as exc:
        connection.unbind()
        raise LDAPUnavailable("LDAP server could not be reached or bound") from exc
    return connection


def _manager_connection() -> Connection:
    if not settings.ldap_base_dn or not settings.ldap_manager_dn or not settings.ldap_manager_password:
        raise LDAPUnavailable("LDAP search bind settings are incomplete")
    connection = _bind(settings.ldap_manager_dn, settings.ldap_manager_password, allow_invalid=False)
    assert connection is not None
    return connection


def authenticate_ldap(email: str, password: str) -> dict[str, str] | None:
    if not password:
        return None
    connection = _manager_connection()
    try:
        escaped_email = escape_filter_chars(email)
        search_filter = settings.ldap_search_filter.replace("{username}", escaped_email)
        bases = [
            base.strip()
            for base in (settings.ldap_search_bases or settings.ldap_base_dn).split("|")
            if base.strip()
        ]
        attributes = {
            settings.ldap_attr_email,
            settings.ldap_attr_username,
            settings.ldap_attr_display_name,
            settings.ldap_attr_first_name,
            settings.ldap_attr_last_name,
        }
        entries = []
        for search_base in bases:
            connection.search(
                search_base,
                search_filter,
                attributes=sorted(attributes),
                size_limit=2,
            )
            entries.extend(connection.entries)
        if len(entries) != 1:
            return None

        entry = entries[0]
        values = {
            str(name).lower(): value
            for name, value in entry.entry_attributes_as_dict.items()
        }

        def attribute(name: str) -> str:
            value = values.get(name.lower(), "")
            if isinstance(value, list):
                return str(value[0]) if value else ""
            return str(value)

        ldap_email = attribute(settings.ldap_attr_email).strip().lower()
        if not ldap_email or ldap_email != email.lower():
            return None
        user_dn = entry.entry_dn
    except LDAPException as exc:
        logger.exception("LDAP user search failed")
        raise LDAPUnavailable("LDAP user search failed") from exc
    finally:
        connection.unbind()

    user_connection = _bind(user_dn, password, allow_invalid=True)
    if user_connection is None:
        return None
    user_connection.unbind()

    display_name = attribute(settings.ldap_attr_display_name).strip()
    if not display_name:
        display_name = " ".join(
            part
            for part in (
                attribute(settings.ldap_attr_first_name).strip(),
                attribute(settings.ldap_attr_last_name).strip(),
            )
            if part
        )
    return {
        "email": ldap_email,
        "display_name": display_name or ldap_email,
    }

