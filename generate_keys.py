from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

# --- PORTABILITY FIX (added) -------------------------------------------
# Original code saved keys to whatever folder the terminal happened to be
# in ("friend_private.pem"), which breaks on other computers/folders.
# We now import fixed, absolute paths from config.py instead. Nothing
# about HOW the keys are generated has changed - only WHERE they are saved.
from config import PRIVATE_KEY_PATH, PUBLIC_KEY_PATH
# -------------------------------------------------------------------------

# Generate RSA Keys
private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
public_key = private_key.public_key()

with open(PRIVATE_KEY_PATH, "wb") as f:
    f.writelines([private_key.private_bytes(encoding=serialization.Encoding.PEM, format=serialization.PrivateFormat.PKCS8, encryption_algorithm=serialization.NoEncryption())])

with open(PUBLIC_KEY_PATH, "wb") as f:
    f.writelines([public_key.public_bytes(encoding=serialization.Encoding.PEM, format=serialization.PublicFormat.SubjectPublicKeyInfo)])

print("Keys Generated. You now have your Private and Public keys locally.")
print(f"Private key: {PRIVATE_KEY_PATH}")
print(f"Public key : {PUBLIC_KEY_PATH}")
