import pytest


@pytest.mark.django_db
def test_user_factory_builds_usable_user(user):
    assert user.check_password("pass-12345-test") and user.email.endswith("@example.com")


@pytest.mark.django_db
def test_auth_client_is_logged_in(auth_client, user):
    assert auth_client.session["_auth_user_id"] == str(user.pk)
