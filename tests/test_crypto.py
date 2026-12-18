import tempfile
import unittest

from securepad import crypto
from securepad.storage import NoteStore

# Cheap KDF params keep the suite fast; one test uses the real defaults.
FAST = crypto.KdfParams(time_cost=1, memory_kib=8 * 1024, parallelism=1)
PW = "correct horse battery staple"


def make_blob(title="Shopping", text="milk, eggs, \u00fcnicode \U0001F511", pw=PW):
    return crypto.encrypt_note(title, text, crypto.derive_key(pw, params=FAST))


class RoundTripTests(unittest.TestCase):
    def test_round_trip(self):
        blob = make_blob()
        title, text, _ = crypto.decrypt_note(blob, PW)
        self.assertEqual(title, "Shopping")
        self.assertEqual(text, "milk, eggs, \u00fcnicode \U0001F511")

    def test_round_trip_default_params(self):
        key = crypto.derive_key(PW)  # real Argon2id defaults (64 MiB, t=3)
        blob = crypto.encrypt_note("t", "secret", key)
        self.assertEqual(crypto.decrypt_note(blob, PW)[1], "secret")

    def test_plaintext_not_in_file(self):
        blob = make_blob(text="TOP-SECRET-CONTENT")
        self.assertNotIn(b"TOP-SECRET-CONTENT", blob)
        self.assertNotIn(PW.encode(), blob)

    def test_fresh_nonce_and_salt(self):
        key = crypto.derive_key(PW, params=FAST)
        a = crypto.encrypt_note("t", "same", key)
        b = crypto.encrypt_note("t", "same", key)
        self.assertNotEqual(crypto.parse_header(a)[0].nonce, crypto.parse_header(b)[0].nonce)
        self.assertNotEqual(a, b)
        other = crypto.derive_key(PW, params=FAST)
        self.assertNotEqual(key.salt, other.salt)

    def test_change_password(self):
        blob = make_blob()
        new_blob = crypto.change_password(blob, PW, "a brand new password")
        self.assertNotEqual(crypto.parse_header(blob)[0].salt, crypto.parse_header(new_blob)[0].salt)
        self.assertEqual(crypto.decrypt_note(new_blob, "a brand new password")[0], "Shopping")
        with self.assertRaises(crypto.DecryptionError):
            crypto.decrypt_note(new_blob, PW)


class FailureTests(unittest.TestCase):
    def test_wrong_password_fails(self):
        blob = make_blob()
        with self.assertRaises(crypto.DecryptionError):
            crypto.decrypt_note(blob, "wrong password")

    def test_tampered_ciphertext_fails(self):
        blob = bytearray(make_blob())
        blob[-20] ^= 0x01
        with self.assertRaises(crypto.DecryptionError):
            crypto.decrypt_note(bytes(blob), PW)

    def test_tampered_title_fails(self):
        blob = make_blob(title="Shopping")
        forged = blob.replace(b"Shopping", b"Shoppinx", 1)
        self.assertEqual(crypto.read_title(forged), "Shoppinx")  # header still parses...
        with self.assertRaises(crypto.DecryptionError):  # ...but authentication fails
            crypto.decrypt_note(forged, PW)

    def test_tampered_nonce_fails(self):
        blob = bytearray(make_blob())
        blob[40] ^= 0xFF  # inside the nonce
        with self.assertRaises(crypto.DecryptionError):
            crypto.decrypt_note(bytes(blob), PW)

    def test_truncated_and_garbage_files_fail(self):
        blob = make_blob()
        for bad in (b"", b"SPAD", blob[:30], blob[:60], b"not a note at all" * 10):
            with self.assertRaises(crypto.DecryptionError):
                crypto.decrypt_note(bad, PW)

    def test_hostile_kdf_params_rejected(self):
        blob = bytearray(make_blob())
        blob[10:14] = (0xFFFFFFFF).to_bytes(4, "big")  # absurd memory cost
        with self.assertRaises(crypto.FormatError):
            crypto.decrypt_note(bytes(blob), PW)


class StorageTests(unittest.TestCase):
    def test_store_lists_titles_and_round_trips(self):
        with tempfile.TemporaryDirectory() as d:
            store = NoteStore(d)
            nid = store.new_id()
            store.save(nid, make_blob(title="Diary", text="dear diary"))
            self.assertEqual([n.title for n in store.list_notes()], ["Diary"])
            self.assertEqual(crypto.decrypt_note(store.load(nid), PW)[1], "dear diary")
            store.delete(nid)
            self.assertEqual(store.list_notes(), [])

    def test_rejects_path_traversal_ids(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                NoteStore(d).load("../../etc/passwd")


if __name__ == "__main__":
    unittest.main()
