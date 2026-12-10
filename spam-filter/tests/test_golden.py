import json

import pytest

from spamfilter import golden
from spamfilter.evaluate import decide_with_policy, short_policy_applies


def test_short_policy_applies():
    pol = {"max_tokens": 3, "require_no_url": True, "thresholds": {"spam": 0.99, "suspicious": 0.95}}
    assert short_policy_applies("lunch at numtoken", pol)
    assert not short_policy_applies("a b c d", pol)
    assert not short_policy_applies("see urltoken", pol)
    assert not short_policy_applies("hi", None)
    pol["require_no_url"] = False
    assert short_policy_applies("see urltoken", pol)


def test_decide_with_policy():
    th = {"spam": 0.9, "suspicious": 0.3}
    pol = {"max_tokens": 3, "require_no_url": True, "thresholds": {"spam": 0.99, "suspicious": 0.95}}
    assert decide_with_policy(0.5, "long enough message here today", th, pol) == "suspicious"
    assert decide_with_policy(0.5, "hi there", th, pol) == "ham"
    assert decide_with_policy(0.97, "hi there", th, pol) == "suspicious"
    assert decide_with_policy(0.995, "hi there", th, None) == "spam"


def _rows():
    return [
        {"id": "h1", "label": 0, "category": "a", "origin": "synthetic", "decision": "ham"},
        {"id": "h2", "label": 0, "category": "a", "origin": "synthetic", "decision": "suspicious"},
        {"id": "h3", "label": 0, "category": "b", "origin": "real", "decision": "spam"},
        {"id": "s1", "label": 1, "category": "c", "origin": "synthetic", "decision": "spam"},
        {"id": "s2", "label": 1, "category": "c", "origin": "synthetic", "decision": "suspicious"},
    ]


def test_summarize():
    s = golden.summarize(_rows())
    o = s["overall"]
    assert o["n_ham"] == 3 and o["n_spam"] == 2
    assert o["ham_spam_tier_fp_rate"] == pytest.approx(1 / 3)
    assert o["ham_banner_rate"] == pytest.approx(2 / 3)
    assert o["spam_recall_spam_tier"] == 0.5 and o["spam_recall_any_flag"] == 1.0
    assert s["by_origin"]["real"]["n_ham"] == 1
    assert s["by_category"]["a"]["ham_banner_rate"] == 0.5


def test_load_items_split_and_real(tmp_path):
    d = tmp_path / "m"
    (d / "real").mkdir(parents=True)
    mk = lambda i, sp, lab, org=None: {"id": i, "subject": "s", "body": "b", "body_format": "text",
                                       "label": lab, "category": "x", "split": sp, **({"origin": org} if org else {})}
    (d / "ham.jsonl").write_text("\n".join(json.dumps(mk(f"h{i}", "dev" if i % 2 else "holdout", 0, "synthetic")) for i in range(4)))
    (d / "spam.jsonl").write_text(json.dumps(mk("s0", "dev", 1, "synthetic")) + "\n")
    (d / "real" / "r.jsonl").write_text(json.dumps(mk("r0", "dev", 0)) + "\n")
    assert len(golden.load_items(d, "all")) == 6
    dev = golden.load_items(d, "dev")
    assert len(dev) == 4 and {x["origin"] for x in dev} == {"synthetic", "real"}
    assert len(golden.load_items(d, "holdout")) == 2
