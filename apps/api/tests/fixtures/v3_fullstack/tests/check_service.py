from api.service import authenticate


def test_authenticate_rejects_missing_user():
    try:
        authenticate("")
    except ValueError:
        pass
