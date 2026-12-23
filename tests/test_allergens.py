import json
from types import SimpleNamespace as NS
from app.rules import ALIASES, violation

def dish(name="X", allergens=(), veg_type="veg", jain=True):
    return NS(name=name, allergens=list(allergens), veg_type=veg_type, jain_friendly=jain)

def user(allergens, diet="nonveg"):
    return NS(diet=diet, allergens=allergens)

def test_wordings_all_match_dataset_tags():
    cases = {"peanut": ["peanut", "Peanuts", " PEANUT "], "tree_nut": ["tree nuts", "Tree-Nut", "nuts"],
             "dairy": ["milk", "Dairy"], "gluten": ["wheat"], "egg": ["eggs"],
             "soy": ["soya"], "shellfish": ["prawns", "shrimp"]}
    for tag, words in cases.items():
        for w in words:
            assert violation(user([w]), dish(allergens=[tag])), (tag, w)

def test_clean_dish_passes():
    assert violation(user(["peanuts", "dairy"]), dish(allergens=["gluten"])) is None

def test_unknown_allergen_falls_back_to_name():
    assert violation(user(["sesame"]), dish(name="Sesame Chikki"))
    assert violation(user(["sesame"]), dish(name="Plain Rice")) is None

def test_empty_allergen_entry_is_ignored():
    assert violation(user([""]), dish()) is None

def test_every_real_dish_tag_is_a_known_alias():
    tags = {a for d in json.load(open("data/dishes.json")) for a in d["allergens"]}
    assert tags <= set(ALIASES.values())

def test_allergy_phrases_still_block():
    cases = {"peanut": ["peanut allergy", "allergic to peanuts", "moongphali", "nuts"],
             "tree_nut": ["no nuts", "cashew", "tree nut allergy"], "gluten": ["gluten-free"],
             "dairy": ["lactose intolerant", "dairy products", "paneer"],
             "shellfish": ["shellfish allergy"], "egg": ["no eggs"]}
    for tag, words in cases.items():
        for w in words:
            assert violation(user([w]), dish(allergens=[tag])), (tag, w)
    assert violation(user(["peanut, dairy"]), dish(allergens=["dairy"]))
