from .storage import get_notes


def authenticate(user):
    if not user:
        raise ValueError("missing user")
    return user


def list_notes(user):
    return get_notes(user)
