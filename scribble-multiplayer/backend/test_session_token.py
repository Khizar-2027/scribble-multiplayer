from app.services.room_service import (
    generate_session_token,
    hash_session_token,
)

token = generate_session_token()
hashed_token = hash_session_token(token)

print("Raw token:", token)
print("Hashed token:", hashed_token)
print("Token length:", len(token))
print("Hash length:", len(hashed_token))

assert token != hashed_token
assert len(hashed_token) == 64
assert hash_session_token(token) == hashed_token

print("All tests passed!")