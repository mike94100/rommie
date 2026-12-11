"""Admin input validation: free-string statuses/roles must 422, not reach PG enums."""

import pytest
from pydantic import ValidationError

from rommie.schemas.admin import UserUpdate
from rommie.schemas.requests import RequestUpdate


@pytest.mark.parametrize("status", ["APPROVED", "DENIED", "PENDING"])
def test_request_update_accepts_decision_states(status):
    assert RequestUpdate(status=status).status == status


@pytest.mark.parametrize("status", ["COMPLETED", "DOWNLOADING", "approved", "whatever"])
def test_request_update_rejects_system_or_bogus_states(status):
    with pytest.raises(ValidationError):
        RequestUpdate(status=status)


@pytest.mark.parametrize("role", ["admin", "user"])
def test_user_update_accepts_known_roles(role):
    assert UserUpdate(role=role).role == role


@pytest.mark.parametrize("role", ["superadmin", "ADMIN", ""])
def test_user_update_rejects_unknown_roles(role):
    with pytest.raises(ValidationError):
        UserUpdate(role=role)
