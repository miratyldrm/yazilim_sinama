from app.models.data_loader import CodeSample, load_dataset
from scripts.prepare_datasets import _module_name, write_jsonl


def test_jsonl_roundtrip(tmp_path):
    samples = [
        CodeSample(id="HumanEval/humaneval_0", dataset="HumanEval",
                   code="def f():\n    return 1\n", tests="def test_f(): pass\n",
                   entry_point="f", split="test", module_name="humaneval_0",
                   meta={"task_id": "HumanEval/0"}),
        CodeSample(id="HumanEval/x", dataset="HumanEval", code="x = 'ç'\n",
                   split="dev", module_name="pkg.mod", standalone=False),
    ]
    assert write_jsonl(samples, tmp_path / "HumanEval.jsonl") == 2
    assert load_dataset("HumanEval", base_dir=tmp_path) == samples


def test_module_name_is_importable():
    assert _module_name("HumanEval/12") == "humaneval_12"
    assert _module_name("01-bubble sort") == "m_01_bubble_sort"
    assert _module_name("a/b/c").isidentifier()
