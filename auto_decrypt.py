import os, time, hashlib
from datetime import datetime
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# --- PORTABILITY FIX (added) -------------------------------------------
# Same reasoning as auto_encrypt.py: use fixed absolute paths from
# config.py instead of bare filenames, so this works no matter which
# folder the terminal window is in. Decryption logic is unchanged.
from config import PRIVATE_KEY_PATH, SECURE_PACKAGE_PATH
# -------------------------------------------------------------------------

def run_decryption():
    pkg_path = SECURE_PACKAGE_PATH
    key_path = PRIVATE_KEY_PATH

    if os.path.exists(pkg_path):
        try:
            # 1. Load Private Key
            with open(key_path, "rb") as f:
                private_key = serialization.load_pem_private_key(f.read(), password=None)

            # 2. Read and Split the Encrypted Package
            with open(pkg_path, "rb") as f:
                enc_session_key = f.read(256)
                iv = f.read(16)
                enc_text = f.read()

            # 3. Decrypt the Session Key and the Data
            session_key = private_key.decrypt(
                enc_session_key,
                padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
            )

            cipher = Cipher(algorithms.AES(session_key), modes.CFB(iv))
            decryptor = cipher.decryptor()
            original_text = decryptor.update(enc_text) + decryptor.finalize()

            # 4. Calculate Hash to verify integrity
            received_hash = hashlib.sha256(original_text).hexdigest()

            # 5. Success Output
            print(f"\n--- BLOCK DECRYPTED ---")
            print(f"Time: {datetime.now().strftime('%H:%M:%S')}")
            print(f"Verified Hash: {received_hash}")
            print(f"Data: {original_text.decode()}")
            print(f"Status: ✅ AUTHENTIC")

        except Exception as e:
            # If the file was edited/hacked, it lands here
            print(f"\n--- ❌ ALERT: DATA TAMPERED OR INVALID ---")
            print(f"Security Error: {e}")

        # --- THE CRITICAL FIX ---
        # We delete the file here (outside the try block)
        # This prevents the "Decryption Failed" infinite loop.
        try:
            os.remove(pkg_path)
            print("Cleanup: secure_package.dat removed from folder.")
        except:
            pass

print("RECEIVER ACTIVE: Waiting for blocks...")
while True:
    run_decryption()
    time.sleep(2)
