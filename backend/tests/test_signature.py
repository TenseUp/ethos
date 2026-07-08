from app.matching.signature import extract_specs, match_confidence, title_similarity


def test_title_similarity_high_for_reordered_tokens():
    a = "65W USB-C Fast Charger Wall Adapter"
    b = "Wall Adapter Fast Charger 65W USB-C"
    assert title_similarity(a, b) > 0.8


def test_title_similarity_low_for_unrelated_products():
    a = "65W USB-C Fast Charger"
    b = "Stainless Steel Water Bottle 32oz"
    assert title_similarity(a, b) < 0.2


def test_extract_specs_finds_wattage_and_capacity():
    specs = extract_specs("Portable Charger 65W 20000mAh USB-C")
    assert ("65", "w") in specs
    assert ("20000", "mah") in specs


def test_conflicting_specs_reject_match_despite_title_overlap():
    a = "65W USB-C Fast Charger Wall Adapter"
    b = "45W USB-C Fast Charger Wall Adapter"
    result = match_confidence(a, b)
    assert not result.is_match
    assert any("conflicting" in r for r in result.reasons)


def test_agreeing_specs_boost_confidence():
    a = "65W USB-C Fast Charger Wall Adapter GaN"
    b = "GaN Wall Adapter USB-C Charger 65W"
    result = match_confidence(a, b)
    assert result.is_match
    assert result.spec_agreement == 1.0


def test_identical_imagery_boosts_confidence_over_title_alone():
    a = "Wireless Earbuds Bluetooth 5.3"
    b = "Bluetooth 5.3 Wireless Earbuds Pro Max"
    without_image = match_confidence(a, b, image_hash_match=None)
    with_image = match_confidence(a, b, image_hash_match=True)
    assert with_image.confidence >= without_image.confidence


def test_different_imagery_reduces_confidence():
    a = "Wireless Earbuds Bluetooth 5.3"
    b = "Wireless Earbuds Bluetooth 5.3"
    with_mismatch = match_confidence(a, b, image_hash_match=False)
    without_signal = match_confidence(a, b, image_hash_match=None)
    assert with_mismatch.confidence < without_signal.confidence
