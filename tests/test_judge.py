import pytest

import judge
import judge_report

D4J_STYLE = """diff --git a/src/A.java b/src/A.java
index 1..2 100644
--- a/src/A.java
+++ b/src/A.java
@@ -10,7 +10,7 @@ class A {
     int x;
-        if ((end < 0) || (end < start)) {
+        if (end < 0) {
             empty = true;
"""


def test_reverse_patch_restores_buggy_to_fixed_direction():
    out = judge.reverse_patch(D4J_STYLE)
    assert "--- a/src/A.java\n+++ b/src/A.java\n" in out
    assert "-        if (end < 0) {\n+        if ((end < 0) || (end < start)) {" in out
    assert "@@ -10,7 +10,7 @@ class A {" in out


def test_split_files_drops_git_headers_and_test_files_can_be_filtered():
    patch = D4J_STYLE + "--- a/tests/test_a.py\n+++ b/tests/test_a.py\n@@ -1 +1 @@\n-a\n+b\n"
    files = judge.split_files(patch)
    assert set(files) == {"src/A.java", "tests/test_a.py"}
    assert not files["src/A.java"].startswith("diff --git")


def test_parse_prompt_extracts_sources_and_failure():
    user = ("Fix the bug.\n\n### File: a.py\n```python\ndef f():\n    return 1\n```\n"
            "\n### Failing test output of the buggy version\n```\nAssertionError\n```\n"
            "\nAnswer with one unified diff")
    sources, failure = judge.parse_prompt([{"role": "user", "content": user}])
    assert sources == {"a.py": "def f():\n    return 1"}
    assert failure == "AssertionError"


def test_excerpt_shows_numbered_lines_around_the_change():
    src = {"a.py": "\n".join(f"line{i}" for i in range(1, 201))}
    patch = "--- a/a.py\n+++ b/a.py\n@@ -100,1 +100,1 @@\n-line100\n+fixed\n"
    text = judge.excerpt(src, [patch])
    assert "  100  line100" in text and "   40  line40" in text and "line10\n" not in text


@pytest.mark.parametrize("text,label", [
    ('{"label": "correct", "confidence": 0.9}', "correct"),
    ('Sure:\n```json\n{"label": "Overfitting", "counterexample": "x=0"}\n```', "overfitting"),
])
def test_parse_verdict(text, label):
    assert judge.parse_verdict(text)["label"] == label


def test_parse_verdict_rejects_unknown_label():
    with pytest.raises(ValueError):
        judge.parse_verdict('{"label": "maybe"}')


def test_parse_judge_spec():
    j = judge.parse_judge("openai:gpt-5.4:medium")
    assert (j["provider"], j["model"], j["effort"], j["name"]) == ("openai", "gpt-5.4", "medium", "openai-gpt-5.4-medium")


def test_kappas():
    a = ["correct", "correct", "overfitting", "unsure"]
    assert judge_report.cohen_kappa(a, a) == pytest.approx(1.0)
    assert judge_report.fleiss_kappa([[x, x, x] for x in a]) == pytest.approx(1.0)
    assert judge_report.cohen_kappa(["correct", "overfitting"], ["overfitting", "correct"]) < 0


def test_route():
    assert judge_report.route(["correct"] * 3) == ("correct", "auto")
    assert judge_report.route(["correct", "unsure"])[1].startswith("human")
    assert judge_report.route(["correct", "unsure", "correct"]) == ("correct", "majority 2/3")
    assert judge_report.route(["correct", "overfitting"])[1] == "human: judges disagree"
    assert judge_report.route(["correct", "overfitting", "correct"]) == ("correct", "majority 2/3")
    assert judge_report.route(["correct", "overfitting", "unsure"])[1].startswith("human")
