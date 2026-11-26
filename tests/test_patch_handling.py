import pytest

import llm
import runtime

GOOD = """--- a/src/m.py
+++ b/src/m.py
@@ -1,3 +1,3 @@
 def f(x):
-    return x - 1
+    return x + 1
 # end
"""


@pytest.mark.parametrize("patch,error", [
    ("", "no unified diff"),
    ("just text", "malformed"),
    (GOOD.replace("a/src/m.py", "src/m.py"), "prefixed"),
    (GOOD.replace("src/m.py", "tests/test_m.py"), "not allowed"),
    (GOOD.replace("src/m.py", "../etc/passwd"), "illegal path"),
    (GOOD.replace("a/src/m.py", "/dev/null"), "creating or deleting"),
    (GOOD.replace("src/m.py", "build.xml"), "not allowed"),
])
def test_validate_patch_rejects(patch, error):
    assert error in runtime.validate_patch(patch, ["src/m.py"])


def test_validate_patch_accepts_allowed_file():
    assert runtime.validate_patch(GOOD, ["src/m.py"]) is None


def test_removed_line_starting_with_dashes_is_not_a_header():
    patch = GOOD.replace("-    return x - 1", "--- not a header")
    assert runtime.patch_paths(patch) == ["src/m.py", "src/m.py"]


def write_repo(tmp_path):
    (tmp_path / "repo" / "src").mkdir(parents=True)
    (tmp_path / "repo" / "src" / "m.py").write_text("def f(x):\n    return x - 1\n# end\n")
    return tmp_path / "repo"


def test_apply_patch_with_wrong_hunk_counts(tmp_path):
    repo = write_repo(tmp_path)
    assert runtime.apply_patch(GOOD.replace("@@ -1,3 +1,3 @@", "@@ -1,9 +1,7 @@"), repo) is None
    assert "x + 1" in (repo / "src" / "m.py").read_text()


def test_apply_patch_rejects_mismatched_context(tmp_path):
    repo = write_repo(tmp_path)
    assert runtime.apply_patch(GOOD.replace(" # end", " # other"), repo)
    assert "x - 1" in (repo / "src" / "m.py").read_text()


def test_apply_patch_reverse(tmp_path):
    repo = write_repo(tmp_path)
    reverse = GOOD.replace("-    return x - 1\n+    return x + 1", "-    return x + 1\n+    return x - 1")
    assert runtime.apply_patch(reverse, repo, reverse=True) is None
    assert "x + 1" in (repo / "src" / "m.py").read_text()


def test_extract_patch():
    assert llm.extract_patch(f"Here:\n```diff\n{GOOD}```\nDone") == GOOD
    assert llm.extract_patch("Sure.\n" + GOOD) == GOOD
    assert llm.extract_patch("I cannot fix this.") == ""
    assert llm.extract_patch(f"```diff\n*** Begin Patch\n{GOOD}*** End Patch\n```") == GOOD


def test_lf_patch_applies_to_crlf_file(tmp_path):
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "A.java").write_bytes(b"class A {\r\n  int f() { return 1; }\r\n}\r\n")
    patch = ("--- a/src/A.java\n+++ b/src/A.java\n@@ -1,3 +1,3 @@\n class A {\n"
             "-  int f() { return 1; }\n+  int f() { return 2; }\n }\n")
    assert runtime.apply_patch(patch, repo) is None
    assert (repo / "src" / "A.java").read_bytes() == b"class A {\r\n  int f() { return 2; }\r\n}\r\n"


def test_lf_files_keep_lf_patches(tmp_path):
    assert runtime.match_line_endings("--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a\n+b\n", tmp_path) == \
        "--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a\n+b\n"


def test_same_files_ignores_whitespace(tmp_path):
    for d, text in (("a", "x = 1\n\n  y = 2\n"), ("b", "x = 1\ny = 2  \n")):
        (tmp_path / d).mkdir()
        (tmp_path / d / "f.py").write_text(text)
    assert runtime.same_files(tmp_path / "a", tmp_path / "b", ["f.py"])
