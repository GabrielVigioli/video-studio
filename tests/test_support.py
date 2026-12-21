"""Checks for the new version notice, the error log and what the diagnostic text may never contain.
Run: python tests/test_support.py
"""
import _path  # noqa: F401  first: it finds the app
import getpass, io, json, os, re, tempfile, time
from types import SimpleNamespace
from unittest.mock import patch
import config, pcsetup, support


def check_version():
    with open(os.path.join(config.ROOT, "installer", "ShortsStudio.iss"), encoding="utf-8-sig") as f:
        assert re.search(r'#define AppVer "(.+)"', f.read())[1] == config.VERSION, "config.VERSION and the installer differ"
    with patch.object(config, "VERSION", "1.4.0"):
        for tag, shown in (("v1.4.1", "1.4.1"), ("v1.10.0", "1.10.0"), ("v1.4.0", ""), ("v1.3.9", ""), ("nightly", ""), ("v2.0", "2.0.0")):
            support._latest.update(at=0)
            with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps({"tag_name": tag}).encode())): assert support.new_version() == shown, tag
        support._latest.update(at=0, tag="")
        with patch("urllib.request.urlopen", side_effect=OSError("offline")) as ask:
            assert support.new_version() == "" and support.new_version() == ""
            assert ask.call_count == 1  # offline: not asked again at every page load


def check_diagnostic():
    key, home = "abcdef-not-a-real-key-123", os.path.expanduser("~")
    leaks = ['"access_token": "ya29.aaaabbbbcccc"', '"refresh_token": "1//ddddeeeeffff"', "client_secret=gggghhhhiiii",
             "OPENROUTER_API_KEY=jjjjkkkkllll", "Authorization: Basic bW1tbW5ubm5v", "SecretChannel"]
    CHANNELS = [{"id": "secret_ch", "name": "SecretChannel", "cwd": ""}, {"id": "tooncapers", "name": "Toon Capers", "cwd": "", "skill": "vs-tooncapers-video"}]
    private = [key, "someone@example.com", "sk_live_abcdefghijklmnop", "eyJhbGciOi-secret", home, home.replace("\\", "\\\\")]
    with tempfile.TemporaryDirectory() as logs, patch.object(config, "LOGS", logs), patch.object(config, "CHANNELS", CHANNELS), patch.object(config, "load_keys", return_value={"X_API_KEY": key}), \
         patch.object(pcsetup, "claude_login", return_value=(True, "someone@example.com")):
        support.start_log()
        try:
            try: raise ValueError(" ".join(private[:3]) + f" token={private[3]} {home}\\x {private[5]}\\\\y {getpass.getuser()} videos\\secret_ch\\x " + " ".join(leaks))
            except ValueError as e: support.log_error("test", e)
            text = support.diagnostic()
        finally:
            for h in list(support.log.handlers): h.close(); support.log.removeHandler(h)
    assert "ValueError" in text and config.VERSION in text and "tooncapers" in text
    for p in private + ["ya29", "ddddeeee", "gggghhhh", "jjjjkkkk", "bW1tbW5", "SecretChannel", "secret_ch"]: assert p.lower() not in text.lower(), p
    if len(getpass.getuser()) > 2: assert not re.search(rf"\b{re.escape(getpass.getuser())}\b", text, re.I)


def check_pack_argument():
    with tempfile.TemporaryDirectory() as t:
        pack = os.path.join(t, "a b.ssengine")
        open(pack, "wb").close()
        assert support.pack_argument(["--browser", pack]) == pack
        assert support.pack_argument([pack + "x", os.path.join(t, "gone.ssengine")]) == ""
        with patch("os.path.isfile", side_effect=AssertionError("asked a server")):
            for far in (r"\\server\s\a.ssengine", "//server/s/a.ssengine", r"\/server\s\a.ssengine"):
                assert support.pack_argument([far]) == "" and not support.open_pack(far)
        assert not support.open_pack(__file__) and support.OPENED["path"] == ""


def check_start_folder():
    """A double click starts the app in the pack's folder: a program planted there must not run instead of the real one."""
    import app
    before = os.getcwd()
    with tempfile.TemporaryDirectory() as downloads:
        pack = os.path.join(downloads, "a.ssengine")
        open(pack, "wb").close()
        os.chdir(downloads)
        try:
            with patch("sys.argv", ["app.py", "a.ssengine"]), patch("os.makedirs"), patch.object(pcsetup, "fresh_path"), patch.object(support, "start_log"), \
                 patch("socket.create_connection"), patch.object(support, "hand_to_running_app", return_value=True) as hand:
                app.main()
            assert os.path.samefile(os.getcwd(), config.ROOT) and os.path.samefile(hand.call_args[0][1], pack)
        finally: os.chdir(before)


def check_prices():
    sales = {"prices": {"a": "25", "bundle": "59"}, "pricesBRL": {"a": "64.90", "bundle": "<b>"}, "country": "BR"}
    assert support.price_labels(sales) == {"a": "R$ 64,90"}  # the store's text never reaches the page unless it is a price
    assert support.price_labels(sales | {"country": None}) == {"a": "US$ 25", "bundle": "US$ 59"}
    assert support.price_labels({}) == {}


def check_show_window():
    """The window comes to the front without pywebview's on_top, which froze the whole app on a second double click."""
    class Window:
        native = SimpleNamespace(Handle=SimpleNamespace(ToInt64=lambda: 7))
        shown = 0
        def show(self): self.shown += 1
        def __setattr__(self, name, value):
            assert name != "on_top", "on_top can freeze the app"
            object.__setattr__(self, name, value)
    window = Window()
    with patch.dict("sys.modules", webview=SimpleNamespace(windows=[window])), patch.object(support, "raise_window") as front, patch.object(support, "log_error") as log:
        support.show_window()
    assert window.shown == 1 and not log.called and (support.system.PLATFORM != "win32" or front.call_args[0] == (7,))


if __name__ == "__main__":
    check_show_window(); check_version(); check_diagnostic(); check_pack_argument(); check_start_folder(); check_prices()
    print("SUPPORT_OK")
