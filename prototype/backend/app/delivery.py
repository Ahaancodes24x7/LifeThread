"""How codes and security alerts reach the user.

The prototype ships one backend, ConsoleDelivery, which prints to the API terminal. A production build plugs
in an SMS gateway (DLT-registered template) and a transactional email provider behind the same interface.
Messages never include anything beyond what the user needs: no names of family members, no amounts.
"""
import json
import logging
import os
import urllib.request
from typing import Protocol

log = logging.getLogger("lifethread.delivery")


class Delivery(Protocol):
    def send(self, kind: str, to: str, text: str) -> None: ...


class ConsoleDelivery:
    def __init__(self) -> None:
        self.outbox: list[tuple[str, str, str]] = []  # inspected by tests

    def send(self, kind: str, to: str, text: str) -> None:
        self.outbox.append((kind, to, text))
        if len(self.outbox) > 200:
            del self.outbox[:100]
        line = f"[LifeThread {kind.upper()} -> {to}] {text}"
        try:
            print(line, flush=True)
        except UnicodeEncodeError:  # e.g. a Windows console on cp1252
            print(line.encode("ascii", "replace").decode("ascii"), flush=True)


class ResendDelivery(ConsoleDelivery):
    """Email through Resend (resend.com) when RESEND_API_KEY and LIFETHREAD_EMAIL_FROM are set.
    Mobile numbers still go to the console: SMS in India needs a DLT-registered sender, out of scope here."""

    def __init__(self, key: str, sender: str) -> None:
        super().__init__()
        self.key, self.sender = key, sender

    def send(self, kind: str, to: str, text: str) -> None:
        if "@" not in to:
            return super().send(kind, to, text)
        subject = "Your LifeThread code" if kind == "otp" else "LifeThread security alert"
        req = urllib.request.Request("https://api.resend.com/emails", method="POST",
                                     data=json.dumps({"from": self.sender, "to": [to], "subject": subject, "text": text}).encode(),
                                     headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                                              "User-Agent": "lifethread-prototype"})
        try:
            urllib.request.urlopen(req, timeout=10).read()
        except Exception as e:  # never leak the code into logs; just record that sending failed
            log.warning("email delivery failed: %s", type(e).__name__)


def _pick() -> Delivery:
    key, sender = os.environ.get("RESEND_API_KEY"), os.environ.get("LIFETHREAD_EMAIL_FROM")
    return ResendDelivery(key, sender) if key and sender else ConsoleDelivery()


delivery: Delivery = _pick()


def otp_message(code: str, purpose: str) -> str:
    what = {"auth": "sign in", "login": "sign in", "signup": "create your account", "recovery": "recover your account",
            "reauth": "confirm it's you", "add_contact": "verify this contact"}.get(purpose, "continue")
    return f"{code} is your LifeThread code to {what}. It expires in 5 minutes. Never share it. LifeThread will never ask for it."


def login_alert(device: str, method: str) -> str:
    return (f"New sign-in to your LifeThread account ({method}, {device}). "
            "If this wasn't you, open LifeThread, go to Privacy & security, and choose Sign out everywhere.")
