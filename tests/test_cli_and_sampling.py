import pytest

import main


def test_dataset_is_case_insensitive_and_defaults():
    args = main.parse_args(["--dataset", "Defects4J", "--sample", "10"])
    assert args.dataset == "defects4j" and args.sample == 10
    assert (args.strategy, args.max_attempts, args.seed, args.workers, args.timeout) == ("both", 3, 42, 1, 300)
    assert not args.dry_run and not args.resume and args.run_id is None and args.model is None


def test_sample_all():
    assert main.parse_args(["--dataset", "all", "--sample", "ALL"]).sample == "all"


@pytest.mark.parametrize("argv", [
    ["--dataset", "SWE-bench", "--sample", "3"],
    ["--dataset", "quixbugs", "--sample", "0"],
    ["--dataset", "quixbugs", "--sample", "-2"],
    ["--dataset", "quixbugs", "--sample", "ten"],
    ["--dataset", "quixbugs", "--sample", "3", "--strategy", "magic"],
    ["--dataset", "quixbugs", "--sample", "3", "--workers", "0"],
    ["--sample", "3"],
])
def test_invalid_arguments_exit(argv):
    with pytest.raises(SystemExit):
        main.parse_args(argv)


def test_sampling_is_deterministic_sorted_and_unique():
    ids = [f"t{i}" for i in range(100)]
    a = main.select_tasks(ids, 10, 42)
    assert a == main.select_tasks(list(reversed(ids)), 10, 42)
    assert a == sorted(a) and len(set(a)) == 10
    assert a != main.select_tasks(ids, 10, 43)


def test_sample_all_and_too_many():
    ids = ["b", "a", "c"]
    assert main.select_tasks(ids, "all", 1) == ["a", "b", "c"]
    with pytest.raises(ValueError, match="exceeds"):
        main.select_tasks(ids, 4, 1)


def test_dataset_all_samples_n_from_each_benchmark():
    args = main.parse_args(["--dataset", "all", "--sample", "2"])
    manifest = main.build_manifest(args, "x", {"model": "m"})
    assert set(manifest["benchmarks"]) == {"quixbugs", "bugsinpy", "defects4j"}
    for name, info in manifest["benchmarks"].items():
        assert len(info["selected"]) == 2
        single = main.build_manifest(main.parse_args(["--dataset", name, "--sample", "2"]), "x", {"model": "m"})
        assert single["benchmarks"][name]["selected"] == info["selected"]


def test_full_task_lists_come_from_benchmark_metadata():
    from datasets import bugsinpy, defects4j, quixbugs
    assert len(quixbugs.list_tasks()) == 40
    assert len(bugsinpy.list_tasks()) == 501
    assert len(defects4j.list_tasks()) == 854
