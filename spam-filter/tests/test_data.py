import pandas as pd
import pytest

from spamfilter import data as D
from spamfilter.preprocess import PREPROCESS_VERSION


def make_csv(path, rows):
    pd.DataFrame(rows, columns=["text", "label", "source_dataset", "duplicate_group"]).to_csv(path, index=False)


def test_validate_frame_ok_and_defaults():
    df = pd.DataFrame({"text": ["a", None], "label": [0, 1], "source_dataset": ["s", None],
                       "duplicate_group": [None, "g"], "extra": [1, 2]})
    out = D.validate_frame(df)
    assert list(out.columns) == list(D.REQUIRED_COLUMNS)
    assert out["text"].tolist() == ["a", ""] and out["source_dataset"].tolist() == ["s", "unknown"]


def test_validate_frame_missing_column():
    with pytest.raises(ValueError, match="missing"):
        D.validate_frame(pd.DataFrame({"text": ["a"], "label": [0]}))


@pytest.mark.parametrize("bad", [[0, 2], [0, None], ["spam", 1]])
def test_validate_frame_bad_labels(bad):
    df = pd.DataFrame({"text": ["a", "b"], "label": bad, "source_dataset": ["s", "s"], "duplicate_group": ["", ""]})
    with pytest.raises(ValueError, match="labels"):
        D.validate_frame(df)


def test_load_split_normalizes_drops_empty_and_caches(tmp_path):
    p = tmp_path / "s.csv"
    make_csv(p, [("Hello <b>World</b> 12!", 0, "A", "g1"), ("", 1, "A", "g2"),
                 ("!!! ???", 1, "B", "g3"), ("Buy now http://x.com", 1, "B", "g4")])
    cache = tmp_path / "cache"
    df = D.load_split(p, cache_dir=cache, n_jobs=1)
    assert df["norm"].tolist() == ["hello world numtoken", "buy now urltoken"]
    files = list(cache.glob("*.pkl"))
    assert len(files) == 1 and PREPROCESS_VERSION in files[0].name
    # second call comes from cache (even if the csv content changes under the same sha argument)
    df2 = D.load_split(p, cache_dir=cache, n_jobs=1)
    pd.testing.assert_frame_equal(df, df2)


def test_cache_key_changes_with_content(tmp_path):
    p = tmp_path / "s.csv"
    make_csv(p, [("one two three", 0, "A", "g")])
    D.load_split(p, cache_dir=tmp_path / "c", n_jobs=1)
    make_csv(p, [("four five six", 1, "A", "g")])
    df = D.load_split(p, cache_dir=tmp_path / "c", n_jobs=1)
    assert df["norm"].tolist() == ["four five six"]
    assert len(list((tmp_path / "c").glob("*.pkl"))) == 2


def test_sha256_file(tmp_path):
    p = tmp_path / "f"
    p.write_bytes(b"abc")
    assert D.sha256_file(p) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_load_splits_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        D.load_splits(tmp_path, cache_dir=None)


def test_fingerprints_cross_format_and_short():
    long_a = "please verify your account now " * 3 + "thanks"
    ea, sa, ha = D.fingerprints(long_a)
    # same words, reordered, with different numbers/urls -> same token-set fingerprint
    long_b = "thanks urltoken " + "now verify your account please " * 2 + "numtoken please verify your account now"
    eb, sb, hb = D.fingerprints(long_b)
    assert ea != eb and sa == sb
    # short texts: exact only
    e, s, h = D.fingerprints("hi there")
    assert s is None and h is None


def _frame(texts, labels=None, source="A"):
    labels = labels or [0] * len(texts)
    return pd.DataFrame({"norm": texts, "label": labels, "source_dataset": source, "duplicate_group": ""})


def test_leakage_audit_detects_and_removes():
    base = "dear customer your account has been suspended please confirm your details immediately thanks now"
    train = _frame([base, "totally different words about cats and dogs playing in the yard together today ok"])
    val = _frame([base, "unique validation message about quarterly planning and budgets for next year team"])
    test = _frame([base + " urltoken", "unique validation message about quarterly planning and budgets for next year team",
                   "another fresh test-only message regarding lunch plans on friday with everyone coming along"])
    report, clean, _ = D.leakage_audit({"train": train, "validation": val, "test": test})
    assert report["pairs"]["validation_in_train"]["any"] == 1
    assert report["pairs"]["test_in_train"]["any"] == 1          # token-set match despite extra url
    assert report["pairs"]["test_in_validation"]["exact"] == 1
    assert len(clean["validation"]) == 1 and len(clean["test"]) == 1
    assert report["rows"]["test"] == {"before": 3, "after": 1}
    assert clean["test"]["norm"].iloc[0].startswith("another fresh")


def test_drop_matching():
    a = D.add_fingerprints(_frame(["one two three four five six seven eight nine ten", "x y z w v u t s r q p"]))
    ref = D.add_fingerprints(_frame(["one two three four five six seven eight nine ten"]))
    assert len(D.drop_matching(a, ref)) == 1
