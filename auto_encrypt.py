import os, time, hashlib
from datetime import datetime
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# --- PORTABILITY FIX (added) -------------------------------------------
# Original code used bare filenames ("message.txt", "friend_public.pem",
# "secure_package.dat") which only worked if the terminal's current folder
# happened to be the project folder. RUN_ALL.py launches this file in a
# brand-new terminal window, so on some computers that window's folder is
# NOT the project folder, and this script would silently fail to find its
# files. We now import fixed, absolute paths from config.py instead.
# The encryption logic itself is 100% unchanged.
from config import MESSAGE_PATH, PUBLIC_KEY_PATH, SECURE_PACKAGE_PATH
# -------------------------------------------------------------------------

def run_encryption():
    msg_path = MESSAGE_PATH
    key_path = PUBLIC_KEY_PATH
    out_path = SECURE_PACKAGE_PATH

    if os.path.exists(msg_path):
        with open(msg_path, "r") as f:
            content = f.read().strip()

        if content:
            # 1. Generate SHA-256 Hash of the original data
            data_hash = hashlib.sha256(content.encode()).hexdigest()

            # 2. Load Public Key
            with open(key_path, "rb") as f:
                public_key = serialization.load_pem_public_key(f.read())

            # 3. AES Encryption Logic
            session_key = os.urandom(32)
            iv = os.urandom(16)
            cipher = Cipher(algorithms.AES(session_key), modes.CFB(iv))
            encryptor = cipher.encryptor()
            encrypted_text = encryptor.update(content.encode()) + encryptor.finalize()

            enc_session_key = public_key.encrypt(
                session_key,
                padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
            )

            # 4. Save Package
            with open(out_path, "wb") as f:
                f.write(enc_session_key)
                f.write(iv)
                f.write(encrypted_text)

            # 5. Clear the message file
            with open(msg_path, "w") as f:
                f.write("")

            timestamp = datetime.now().strftime("%H:%M:%S")
            print(f"--- BLOCK PRODUCED ---")
            print(f"[{timestamp}] Hash: {data_hash}")
            print(f"Status: secure_package.dat created and ready.")

print("SYSTEM ACTIVE: Type in message.txt and SAVE to encrypt.")
while True:
    run_encryption()
    time.sleep(2)
