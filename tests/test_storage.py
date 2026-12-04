import pytest

from fiscal_receipts.storage import LocalStorage, S3Storage, build_key, safe_filename


def test_build_key_and_sanitize():
    assert safe_filename("../../etc/passwd") == "passwd"
    assert safe_filename("recibo ção?.pdf") == "recibo_o_.pdf"
    key = build_key("11222333000181", "ECD", "2025", "a b.txt", "f" * 64)
    assert key == "11222333000181/ECD/2025/ffffffffffff_a_b.txt"


def test_local_storage_roundtrip_and_traversal(tmp_path):
    st = LocalStorage(tmp_path)
    st.put("x/y/z.txt", b"ok", "text/plain")
    assert st.get("x/y/z.txt") == b"ok" and st.exists("x/y/z.txt")
    with pytest.raises(ValueError):
        st.put("../fora.txt", b"x", "text/plain")


def test_s3_storage_sets_encryption():
    class Fake:
        def __init__(self):
            self.objs = {}

        def put_object(self, **kw):
            self.objs[kw["Key"]] = kw

        def get_object(self, Bucket, Key):
            import io
            return {"Body": io.BytesIO(self.objs[Key]["Body"])}

        def head_object(self, Bucket, Key):
            if Key not in self.objs:
                raise KeyError(Key)

    fake = Fake()
    st = S3Storage("bkt", "recibos", sse="aws:kms", kms_key_id="kid", client=fake)
    st.put("a.txt", b"1", "text/plain")
    put = fake.objs["recibos/a.txt"]
    assert put["ServerSideEncryption"] == "aws:kms" and put["SSEKMSKeyId"] == "kid"
    assert st.get("a.txt") == b"1" and st.exists("a.txt") and not st.exists("b.txt")
