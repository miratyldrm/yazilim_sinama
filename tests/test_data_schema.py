from testgen.data.prepare import _module_name
from testgen.data.schema import CodeSample, read_jsonl, write_jsonl


def test_jsonl_roundtrip(tmp_path):
    samples = [
        CodeSample(id="humaneval/humaneval_0", dataset="humaneval", split="test",
                   module_name="humaneval_0", source="def f():\n    return 1\n",
                   reference_tests="def test_f(): pass\n", entry_point="f",
                   meta={"task_id": "HumanEval/0"}),
        CodeSample(id="testgeneval/x", dataset="testgeneval", split="dev",
                   module_name="pkg.mod", source="x = 'ç'\n", standalone=False),
    ]
    path = tmp_path / "out.jsonl"
    assert write_jsonl(samples, path) == 2
    assert list(read_jsonl(path)) == samples


def test_module_name_is_importable():
    assert _module_name("HumanEval/12") == "humaneval_12"
    assert _module_name("01-bubble sort") == "m_01_bubble_sort"
    assert _module_name("a/b/c").isidentifier()
