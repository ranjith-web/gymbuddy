from types import SimpleNamespace

from app.catalog import get_catalog
from app.models.tables import Goal
from app.planning.rules_selector import RuleSelector, family, reason, rotation
from app.planning.selector import SlotRequest


def cands(slot, experience="intermediate"):
    rank = {"beginner": 0, "intermediate": 1, "advanced": 2}[experience]
    return [e for e in get_catalog().candidates(slot) if e.difficulty.rank <= rank]


def user(**kw):
    return SimpleNamespace(**{**dict(goal=Goal.six_pack, experience="beginner", restrictions=[]), **kw})


def test_equipment_alternates_between_cycles():
    seq = rotation(cands("chest.flat_press"), "intermediate", [])
    fams = [family(e) for e in seq]
    assert len(set(fams)) > 1
    # Round-robin: the first pass visits every family before any repeats.
    n = len(set(fams))
    assert len(set(fams[:n])) == n


def test_beginners_start_on_stable_equipment():
    seq = rotation(cands("chest.flat_press", "beginner"), "beginner", [])
    order = ["machine", "smith", "cable", "dumbbell", "bodyweight", "plate", "ez_bar", "landmine", "barbell", "other"]
    firsts = [family(e) for e in seq[: len({family(e) for e in seq})]]
    assert firsts == sorted(firsts, key=order.index)


def test_harder_variations_come_later_within_a_family():
    seq = rotation(cands("back.vertical_pull_bw"), "intermediate", [])
    ranks = [e.difficulty.rank for e in seq if family(e) == family(seq[0])]
    assert ranks == sorted(ranks)


def test_last_months_picks_go_last():
    cs = cands("biceps.curl")
    recent = [cs[0].id, cs[1].id]
    seq = rotation(cs, "intermediate", recent)
    assert {e.id for e in seq[-2:]} == set(recent)
    assert len(seq) == len(cs)


def test_reasons_mention_protected_joints():
    e = next(e for e in cands("legs.squat_variation") if "knee" not in e.stress)
    assert "easy on your knee" in reason(e, None, ["knee"])
    m = next((e for e in cands("legs.squat_variation") if e.stress.get("knee") and e.stress["knee"].value == "moderate"), None)
    if m:
        assert "keep it controlled" in reason(m, None, ["knee"])


def test_joint_note_only_where_the_slot_loads_that_joint():
    pull = cands("back.vertical_pull_machine", "beginner")[0]
    assert "knee" not in reason(pull, None, ["knee"], {"shoulder"})
    squat = next(e for e in cands("legs.squat_variation") if "knee" not in e.stress)
    assert "easy on your knee" in reason(squat, None, ["knee"], {"knee"})


def test_selector_covers_every_requested_slot():
    reqs = [SlotRequest(k, 3, cands(k, "beginner")) for k in ["back.horizontal_row", "abs.lower", "cardio.conditioning"]]
    sel = RuleSelector().select(user(restrictions=["shoulder"]), reqs)
    for r in reqs:
        assert sorted(sel.order[r.key]) == sorted(e.id for e in r.candidates)
        assert all(sel.reasons[r.key][i] for i in sel.order[r.key])
    assert "belly specifically" in sel.coach_note
    assert "shoulder" in sel.coach_note
