"""Verify import and rollback using disposable keys, channels and skill folders only."""
import _path  # noqa: F401  first: it finds the app
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import channels
import config
import engine_pack
import routes


def archive(files):
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w", zipfile.ZIP_DEFLATED) as z:
        for path, value in files.items():
            z.writestr(path, value)
    return body.getvalue()


def post(query, body, length=None):
    class Request:
        path = "/api/engine_import?" + query
        headers = {"Content-Length": str(len(body) if length is None else length)}
        rfile = io.BytesIO(body)
    response = routes.post_engine_import(Request())
    return response if isinstance(response, tuple) else (response, 200)


class ImportTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.private = Ed25519PrivateKey.generate()
        self.enterContext(patch.dict(engine_pack.TRUSTED_KEYS, {"qa": self.private.public_key().public_bytes_raw()}, clear=True))
        self.enterContext(patch.multiple(config, VIDEOS=str(self.root/"videos"), SKILLS=str(self.root/"skills"),
                                         CHJSON=str(self.root/"channels.json"), CHANNELS=[], CH={}))
        self.man = {"id":"local_demo","skill":"local-demo","name":"Local Demo","version":"1.0"}
        self.files = {"engine.json":json.dumps(self.man).encode(), "skill/SKILL.md":b"# Local Demo",
                      "engine/_engine/make.py":b"raise AssertionError('must never execute on import')"}

    def signed(self, key_id="qa", private=None, version="1.0"):
        private = private or self.private
        files = self.files | {"engine.json": json.dumps(self.man | {"version": version}).encode()}
        records = {k:dict(size=len(v),sha256=hashlib.sha256(v).hexdigest()) for k,v in files.items()}
        release = json.dumps(dict(schema=1,key_id=key_id,files=records)).encode()
        return dict(files, **{"release.json":release, "release.sig":private.sign(release)})

    def install(self, body, signed=True, overwrite=False):
        flag = "&signed=1" if signed else ""
        info, status = post("preview=1"+flag,body)
        self.assertEqual(status,200,info)
        self.assertEqual(info["verified"],signed)
        self.assertEqual(info["digest"],hashlib.sha256(body).hexdigest())
        return post("digest="+info["digest"]+flag+("&overwrite=1" if overwrite else ""),body)

    def test_preview_signature_and_confirmation(self):
        raw = archive(self.signed())
        preview, status = post("signed=1&preview=1",raw)
        self.assertEqual(status,200,preview)
        self.assertTrue(preview["verified"])
        self.assertEqual(preview["files"],2)
        self.assertEqual(post("signed=1",raw)[1],400)
        self.assertEqual(post("signed=1&digest="+"0"*64,raw)[1],409)
        self.assertFalse(list(self.root.iterdir()))
        result, status = self.install(raw)
        self.assertEqual(status,200,result)
        self.assertEqual(result["id"],"local_demo")
        self.assertTrue(config.CH["local_demo"]["signed_install"])
        self.assertEqual(self.install(archive(self.files),False,True)[1],409)
        self.assertTrue(config.CH["local_demo"]["signed_install"])

    def test_modified_or_untrusted_package_never_falls_back(self):
        signed = self.signed()
        for bad in [{"release.sig":bytes(64)}, {"release.json":signed["release.json"]+b" "},
                    {"skill/SKILL.md":b"changed"}, {"engine/extra.txt":b"extra"}]:
            self.assertEqual(post("preview=1",archive(signed|bad))[1],400)
        del signed["release.sig"]
        self.assertEqual(post("preview=1",archive(signed))[1],400)
        with patch.dict(engine_pack.TRUSTED_KEYS,{},clear=True):
            self.assertEqual(post("preview=1",archive(self.signed()))[1],400)
        self.assertEqual(post("preview=1&signed=1",archive(self.files))[1],400)
        self.assertFalse(list(self.root.iterdir()))

    def test_names_limits_and_short_read(self):
        for name in ("engine/../out","engine/aux.txt","engine/file:stream","engine/foo.",
                     "engine/_ENGINE/MAKE.PY","engine/dir//file","/engine/f"):
            self.assertEqual(post("preview=1",archive(self.files|{name:b"x"}))[1],400,name)
        # ZipInfo on Windows normalizes backslashes when writing, so put one in both headers afterwards.
        body=archive(self.files|{"engine/dir/test":b"x"}).replace(b"engine/dir/test",b"engine/dir\\test")
        self.assertEqual(post("preview=1",body)[1],400)
        for field in ("name", "id", "skill"):
            bad=self.files|{"engine.json":json.dumps(self.man|{field:123}).encode()}
            self.assertEqual(post("preview=1",archive(bad))[1],400)
        link = zipfile.ZipInfo("engine/link")
        link.create_system=3
        link.external_attr=0o120777 << 16
        self.assertEqual(post("preview=1",archive(self.files|{link:b"outside"}))[1],400)
        body=archive(self.files)
        self.assertEqual(post("preview=1",body,len(body)+4)[1],400)
        self.assertEqual(post("preview=1",b"",engine_pack.MAX_PACK+1)[1],413)
        self.assertEqual(post("example=1",body)[1],400)
        self.assertFalse(list(self.root.iterdir()))

    def test_failed_update_rolls_back_both_folders(self):
        raw=archive(self.files)
        self.assertEqual(self.install(raw,False)[1],200)
        base=self.root/"videos"/"local_demo"
        episode=base/"episode"/"story.txt"
        episode.parent.mkdir()
        episode.write_text("Keep me")
        before={p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.files.update({"skill/SKILL.md":b"new skill", "engine/_engine/make.py":b"new version",
                           "engine/_engine/new.txt":b"new file", "engine.json":json.dumps(self.man|{"version":"2.0"}).encode()})
        real_replace=os.replace
        failed=[]
        def locked_json(source,target,*args,**kwargs):
            if Path(target)==Path(config.CHJSON) and not failed:
                failed.append(True)
                raise PermissionError("simulated locked JSON")
            return real_replace(source,target,*args,**kwargs)
        with patch("os.replace",side_effect=locked_json):
            self.assertGreaterEqual(self.install(archive(self.files),False,True)[1],400)
        self.assertTrue(failed)
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertEqual(config.CH["local_demo"]["engine"],"1.0")
        self.assertEqual(self.install(archive(self.files),False,True)[1],200)
        self.assertEqual(episode.read_text(),"Keep me")
        self.assertEqual(config.CH["local_demo"]["engine"],"2.0")

    def test_shared_skill_is_not_a_valid_overwrite_target(self):
        self.assertEqual(self.install(archive(self.files),False)[1],200)
        other=self.man|{"id":"different","name":"Different"}
        body=archive(self.files|{"engine.json":json.dumps(other).encode(),"skill/SKILL.md":b"different"})
        self.assertEqual(self.install(body,False,True)[1],409)
        self.assertEqual((self.root/"skills"/"local-demo"/"SKILL.md").read_bytes(),b"# Local Demo")

    def test_episode_and_install_origin_are_preserved(self):
        self.assertEqual(self.install(archive(self.files),False)[1],200)
        episode=self.root/"videos"/"local_demo"/"episode"
        episode.mkdir()
        (episode/"story.txt").write_text("original")
        changed=archive(self.files|{"engine/episode/story.txt":b"replacement"})
        self.assertEqual(self.install(changed,False,True)[1],409)
        self.assertEqual((episode/"story.txt").read_text(),"original")
        self.assertEqual(self.install(archive(self.signed()),True,True)[1],409)
        self.assertFalse(config.CH["local_demo"].get("signed_install"))

    def test_older_version_is_refused_when_signed_and_confirmed_when_plain(self):
        plain = lambda version: archive(self.files | {"engine.json": json.dumps(self.man | {"version": version}).encode()})
        self.assertEqual(self.install(archive(self.signed(version="1.10")))[1], 200)
        before = (self.root/"channels.json").read_bytes()
        for overwrite in (False, True):  # confirming does not get around it
            error, status = self.install(archive(self.signed(version="1.9")), overwrite=overwrite)
            self.assertEqual((status, type(error["error"])), (409, str), error)
        self.assertEqual((self.root/"channels.json").read_bytes(), before)
        self.assertEqual(self.install(archive(self.signed(version="1.10")), overwrite=True)[1], 200)  # a repair
        self.assertEqual(self.install(archive(self.signed(version="2.0")), overwrite=True)[1], 200)
        self.assertEqual(post("signed=1&preview=1", archive(self.signed(version="latest")))[1], 400)

        self.man.update(id="my_own", skill="my-own", name="My Own")
        self.assertEqual(self.install(plain("1.10"), signed=False)[1], 200)
        for version, older in (("1.9", True), ("1.10.0", False), ("1.11", False), ("beta", False)):
            error, status = self.install(plain(version), signed=False)
            self.assertEqual((status, error["error"]["older"]), (409, older), version)
        self.assertEqual(self.install(plain("1.9"), signed=False, overwrite=True)[1], 200)
        self.assertEqual(config.CH["my_own"]["engine"], "1.9")

    def test_key_rotation(self):
        """Old and new keys live together in one app release; a later release drops the old one."""
        new = Ed25519PrivateKey.generate()
        self.assertEqual(self.install(archive(self.signed()))[1], 200)
        by_new_key = archive(self.signed("qa2", new, "1.1"))
        self.assertEqual(post("signed=1&preview=1", by_new_key)[1], 400)  # an app that does not know the new key yet
        engine_pack.TRUSTED_KEYS["qa2"] = new.public_key().public_bytes_raw()
        self.assertEqual(post("signed=1&preview=1", archive(self.signed()))[1], 200)
        self.assertEqual(self.install(by_new_key, overwrite=True)[1], 200)
        self.assertEqual(post("signed=1&preview=1", archive(self.signed("qa2")))[1], 400)  # the old key under the new name
        del engine_pack.TRUSTED_KEYS["qa"]
        self.assertEqual(post("signed=1&preview=1", archive(self.signed(version="9.0")))[1], 400)
        self.assertEqual(config.CH["local_demo"]["engine"], "1.1")  # what is installed stays
        self.assertEqual(self.install(archive(self.signed("qa2", new, "1.2")), overwrite=True)[1], 200)

    def test_first_install_failure_leaves_no_channel_or_skill(self):
        real_replace=os.replace
        def fail_on_engine(source,target,*args,**kwargs):
            if Path(target).name=="make.py":
                raise PermissionError("busy engine file")
            return real_replace(source,target,*args,**kwargs)
        with patch("os.replace",side_effect=fail_on_engine):
            self.assertGreaterEqual(self.install(archive(self.files),False)[1],400)
        self.assertFalse(list(self.root.iterdir()))
        self.assertFalse(config.CH)


if __name__=="__main__":
    unittest.main()

