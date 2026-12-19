"""Account storage rules: hashing, lockout, recovery, export and deletion."""
import datetime as dt

import pytest

from geospatial_screener import accounts as acc
from geospatial_screener import learning as L


@pytest.fixture
def db(tmp_path):
    return tmp_path / "a.db"


def reg(db, email="a@example.com", role="applicant", pw="Correct-horse-9"):
    return acc.register(email, pw, "Ada Lovelace", role, organization="Org" if role == "employer" else "", consent=True, path=db)


def test_password_is_hashed_and_verifiable(db):
    reg(db)
    with acc.connect(db) as con:
        row = con.execute("SELECT pw_hash, recovery_hash FROM users").fetchone()
    assert "Correct-horse-9" not in row["pw_hash"] and row["pw_hash"].startswith("scrypt$")
    assert acc.verify_secret("Correct-horse-9", row["pw_hash"]) and not acc.verify_secret("nope", row["pw_hash"])


@pytest.mark.parametrize("pw", ["short", "password123", "aaaaaaaaaaaa", "alllowercase"])
def test_weak_passwords_rejected(db, pw):
    with pytest.raises(acc.AccountError):
        acc.register("w@example.com", pw, "Wes", "applicant", consent=True, path=db)


def test_consent_and_role_validation(db):
    with pytest.raises(acc.AccountError, match="Privacy"):
        acc.register("c@example.com", "Correct-horse-9", "Cy", "applicant", consent=False, path=db)
    with pytest.raises(acc.AccountError):
        acc.register("c@example.com", "Correct-horse-9", "Cy", "admin", consent=True, path=db)
    with pytest.raises(acc.AccountError, match="organization"):
        acc.register("c@example.com", "Correct-horse-9", "Cy", "employer", consent=True, path=db)


def test_duplicate_email_gives_no_enumeration_hint(db):
    reg(db)
    with pytest.raises(acc.AccountError) as e:
        reg(db)
    assert "already" in str(e.value) and "sign in" in str(e.value)    # same wording for any failure to create
    with pytest.raises(acc.AccountError) as bad:
        acc.authenticate("unknown@example.com", "Whatever-123", db)
    with pytest.raises(acc.AccountError) as bad2:
        acc.authenticate("a@example.com", "Wrong-password-1", db)
    assert str(bad.value) == str(bad2.value)                           # unknown e-mail and wrong password look identical


def test_lockout_after_repeated_failures(db):
    reg(db)
    for _ in range(acc.MAX_FAILS):
        with pytest.raises(acc.AccountError):
            acc.authenticate("a@example.com", "Wrong-password-1", db)
    with pytest.raises(acc.AccountError, match="Too many"):
        acc.authenticate("a@example.com", "Correct-horse-9", db)       # even the right password is refused while locked
    with acc.connect(db) as con:                                       # simulate the lock expiring
        con.execute("UPDATE users SET locked_until=?", ((dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)).isoformat(),))
    assert acc.authenticate("a@example.com", "Correct-horse-9", db)["email"] == "a@example.com"


def test_recovery_code_resets_password_once(db):
    _, code = reg(db)
    new_code = acc.reset_password("a@example.com", code, "Another-strong-pw-7", db)
    assert new_code != code
    assert acc.authenticate("a@example.com", "Another-strong-pw-7", db)
    with pytest.raises(acc.AccountError):
        acc.reset_password("a@example.com", code, "Third-strong-pw-8", db)      # old code is single-use


def test_export_and_delete_remove_everything(db):
    user, _ = reg(db)
    acc.save_assessment(user["id"], "GIS Analyst", 55, "possible", [{"key": "x"}], db)
    acc.set_progress(user["id"], "nb_dem", True, db)
    data = acc.export_data(user["id"], db)
    assert data["account"]["email"] == "a@example.com" and data["assessments"] and data["learning_progress"]
    assert "pw_hash" not in str(data) and "recovery" not in str(data)
    with pytest.raises(acc.AccountError):
        acc.delete_account(user["id"], "wrong", db)
    acc.delete_account(user["id"], "Correct-horse-9", db)
    assert acc.user_count(db) == 0
    with acc.connect(db) as con:
        assert con.execute("SELECT COUNT(*) FROM assessments").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM progress").fetchone()[0] == 0
        assert not con.execute("SELECT 1 FROM audit WHERE user_ref=?", (f"user:{user['id']}",)).fetchone()


def test_learning_catalog_is_consistent():
    import yaml
    from tests.conftest import ROOT
    lib = yaml.safe_load((ROOT / "config" / "skill_library.yaml").read_text(encoding="utf-8"))["areas"]
    cat = L.catalog()
    for r in cat["resources"]:
        assert r["url"].startswith("https://"), r["id"]
        assert set(r["areas"]) <= set(lib), r["id"]
        assert r["level"] in L.LEVEL_ORDER and r["source"] in cat["sources"]
    for p in cat["paths"]:
        assert set(p["steps"]) <= set(cat["by_id"]), p["id"]
    assert set(lib) == set(cat["youtube_queries"]) and all(any(a in r["areas"] for r in cat["resources"]) for a in lib)


def test_plan_prioritises_the_biggest_weighted_gaps_and_beginners_get_foundations():
    gaps = [{"key": "spatial_coding", "label": "Coding", "weight": 40, "pct": 20, "missing": ["python"]},
            {"key": "cartography_design", "label": "Maps", "weight": 10, "pct": 30, "missing": []},
            {"key": "remote_sensing", "label": "RS", "weight": 30, "pct": 85, "missing": []}]
    plan = L.plan_from_gaps(gaps, "gis_analyst")
    assert [f["key"] for f in plan["focus"]] == ["spatial_coding", "cartography_design"]      # strong area excluded, big gap first
    assert plan["focus"][0]["resources"][0]["level"] == "Beginner"
    assert plan["path"]["id"] == "gis_analyst" and plan["focus"][0]["video"]["url"].startswith("https://www.youtube.com/results")
