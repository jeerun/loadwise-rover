"""The judge-site stager's private-material scan: home folders of any account on Windows, Linux and macOS."""
import unittest

if __package__:
    from .stage_judge_site import scan_text
else:
    from stage_judge_site import scan_text

HOME_PATHS = [r"C:\Users\someone\repo\submission", r'{"cwd": "D:\\Users\\someone\\repo"}', "file:///E:/Users/x/a.html",
              "/home/runner/work/repo/build.log", "HOME=/home/alice", "/Users/Someone/Library/Caches",
              '"/users//someone/x"', "cd /home/bob && make", r"f:\users\bob"]
PUBLIC_TEXT = ["https://example.invalid/home/index.html", "https://github.com/users/someone/projects",
               "results/home/plan.json", '<a href="#home">Home</a>', "./users/list.json", "http://users.example/",
               "https://example.invalid/home", "api/home/v1", "submission/Fleet-Orders.html?camera=onboard-front#drive"]


class HomeFolders(unittest.TestCase):
    def test_home_folders_of_any_account_are_rejected(self):
        for text in HOME_PATHS:
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "home folder"):
                scan_text(text.encode())

    def test_the_account_name_is_not_echoed(self):
        with self.assertRaises(ValueError) as caught:
            scan_text(b"/home/someone/repo")
        self.assertNotIn("someone", str(caught.exception))

    def test_urls_and_relative_paths_pass(self):
        for text in PUBLIC_TEXT:
            with self.subTest(text=text):
                scan_text(text.encode())

    def test_other_markers_still_apply(self):
        # The key marker is assembled at run time, so no key header appears in the repository text.
        for text in ("~/.ssh/known_hosts", "operator-local.json", "-----begin " + "openssh private key", "github_pat_x"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                scan_text(text.encode())


if __name__ == "__main__":
    unittest.main()
