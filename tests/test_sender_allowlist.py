"""Sender allowlist tests."""

from app.config import settings
from app.security import is_allowed_sender, log_sender, parse_allowed_senders


def _set_allowed_senders(value: str):
    settings.allowed_senders = value


class TestParseAllowedSenders:
    def test_empty_string_denies_all(self) -> None:
        _set_allowed_senders("")
        assert parse_allowed_senders() == set()

    def test_whitespace_only_denies_all(self) -> None:
        _set_allowed_senders("   ")
        assert parse_allowed_senders() == set()

    def test_single_sender(self) -> None:
        _set_allowed_senders("9876543210")
        assert parse_allowed_senders() == {"9876543210"}

    def test_multiple_senders(self) -> None:
        _set_allowed_senders("9876543210, 1234567890, 5550001111")
        assert parse_allowed_senders() == {"9876543210", "1234567890", "5550001111"}

    def test_alphanumeric_entries_accepted(self) -> None:
        _set_allowed_senders("9876543210, abc, 1234567890")
        assert parse_allowed_senders() == {"9876543210", "abc", "1234567890"}

    def test_bsuid_accepted(self) -> None:
        _set_allowed_senders("BSUID123, 9876543210")
        assert parse_allowed_senders() == {"BSUID123", "9876543210"}


class TestIsAllowedSender:
    def test_empty_allowlist_denies_all(self) -> None:
        _set_allowed_senders("")
        assert is_allowed_sender("9876543210") is False
        assert is_allowed_sender(None) is False

    def test_allowed_sender(self) -> None:
        _set_allowed_senders("9876543210")
        assert is_allowed_sender("9876543210") is True

    def test_denied_sender(self) -> None:
        _set_allowed_senders("9876543210")
        assert is_allowed_sender("1234567890") is False

    def test_none_sender_denied(self) -> None:
        _set_allowed_senders("9876543210")
        assert is_allowed_sender(None) is False

    def test_bsuid_allowed(self) -> None:
        _set_allowed_senders("BSUID123")
        assert is_allowed_sender("BSUID123") is True

    def test_bsuid_denied(self) -> None:
        _set_allowed_senders("BSUID123")
        assert is_allowed_sender("OTHER_BSUID") is False


class TestLogSender:
    def test_none_returns_unknown(self) -> None:
        assert log_sender(None) == "unknown"

    def test_short_number_masked(self) -> None:
        assert log_sender("12") == "**"

    def test_long_number_last_two_digits(self) -> None:
        assert log_sender("9876543210") == "**10"

    def test_bsuid_last_two_chars(self) -> None:
        assert log_sender("BSUID123") == "**23"
