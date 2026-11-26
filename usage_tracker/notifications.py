import json
import logging
import smtplib
import ssl
from contextlib import suppress
from email.errors import HeaderParseError
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from .files import replace_after_write


def email_address(value, setting):
    try:
        if not value.isascii() or any(not char.isprintable() for char in value):
            raise ValueError
        address = Address(addr_spec=value)
        if not address.username or not address.domain:
            raise ValueError
    except (ValueError, HeaderParseError):
        raise RuntimeError(f"Enter a valid email address in {setting}.") from None
    return address.addr_spec


def send_alert(host, port, smtp_user, app_password, recipients, snapshot):
    message = EmailMessage()
    message["From"] = smtp_user
    message["To"] = "undisclosed-recipients:;"
    message["Subject"] = f"JSON Cargo quota reached | {snapshot.date}"
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid()
    message.set_content(
        "The JSON Cargo request quota has been reached.\n\n"
        f"Captured at {snapshot.date} {snapshot.time} (America/Bogota)\n"
        f"Plan: {snapshot.plan}\n"
        f"Request limit: {snapshot.requests_total:,}\n"
        f"Requests used: {snapshot.requests_made:,}\n"
        f"Requests remaining: {snapshot.requests_available:,}\n"
        f"Usage: {snapshot.usage_ratio:.2%}\n"
    )

    try:
        smtp = smtplib.SMTP(host, port, timeout=20)
        try:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(smtp_user, app_password)
            return smtp.send_message(message, from_addr=smtp_user, to_addrs=recipients)
        finally:
            with suppress(OSError, smtplib.SMTPException):
                smtp.quit()
            smtp.close()
    except smtplib.SMTPResponseException as error:
        raise RuntimeError(f"Google SMTP returned status {error.smtp_code}.") from None
    except (OSError, smtplib.SMTPException) as error:
        raise RuntimeError(f"Google SMTP failed ({type(error).__name__}).") from None


def notify_if_quota_reached(snapshot, config, state_file):
    if not snapshot.quota_reached:
        return

    raw_recipients = (config.get("ALERT_RECIPIENTS") or "").split(",")
    recipients = {}
    for raw_address in raw_recipients:
        if raw_address.strip():
            address = email_address(raw_address.strip(), "ALERT_RECIPIENTS")
            recipients.setdefault(address.casefold(), address)
    if not recipients:
        raise RuntimeError("Set ALERT_RECIPIENTS in .env to send the quota alert.")

    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    day = snapshot.date.isoformat()
    if not isinstance(state, dict):
        raise RuntimeError("The alert state file has an invalid format.")
    saved_recipients = state.get(day, [])
    if not isinstance(saved_recipients, list) or any(
        not isinstance(address, str) for address in saved_recipients
    ):
        raise RuntimeError("The alert state file has an invalid recipient list.")
    delivered = set(saved_recipients)
    pending = [address for key, address in recipients.items() if key not in delivered]
    if not pending:
        return

    smtp_user = email_address((config.get("SMTP_USER") or "").strip(), "SMTP_USER")
    app_password = "".join((config.get("SMTP_APP_PASSWORD") or "").split())
    if not app_password or app_password == "replace_with_your_app_password":
        raise RuntimeError("Set SMTP_APP_PASSWORD to a Google App Password in .env.")

    host = (config.get("SMTP_HOST") or "smtp.gmail.com").strip()
    try:
        port = int(config.get("SMTP_PORT") or 587)
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise RuntimeError("SMTP_PORT must be between 1 and 65535.") from None

    refused = send_alert(host, port, smtp_user, app_password, pending, snapshot)
    accepted = {address.casefold() for address in pending if address not in refused}
    if accepted:
        state[day] = sorted(delivered | accepted)
        with replace_after_write(state_file) as temporary:
            temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        logging.info("Quota alert accepted by SMTP for %d recipient(s).", len(accepted))
    if refused:
        raise RuntimeError(f"Google SMTP refused {len(refused)} recipient(s).")
