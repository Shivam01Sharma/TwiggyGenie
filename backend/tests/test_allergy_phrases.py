"""Phrases written before the detector first saw them. None was changed after its first run.

First run of the first thirty: 22 passed, and the 8 others were missed allergies. The causes were
then fixed as general rules, and LATER was written to see how well those hold on new wording: 9 of
its 15 passed at first (5 missed, 1 false alarm). Expect some unusual wording to be missed still.
"""

import pytest

from app.agent.understand import stated_allergens

PHRASES = [
    ("my face puffs up whenever I have shrimp", {"shellfish"}),
    ("last time I had walnuts I couldn't breathe", {"tree_nut"}),
    ("I carry an EpiPen for peanuts", {"peanut"}),
    ("milk upsets my stomach, so what can I get?", {"dairy"}),
    ("almonds make my mouth itch", {"tree_nut"}),
    ("eggs and I don't get along", {"egg"}),
    ("dairy goes straight through me", {"dairy"}),
    ("one bite of crab and I'm in the ER", {"shellfish"}),
    ("I went into anaphylactic shock after eating cashews", {"tree_nut"}),
    ("my daughter gets a rash from soy sauce", {"soy"}),
    ("wheat bloats me terribly", {"gluten"}),
    ("I have celiac disease", {"gluten"}),
    ("please be careful, prawns could kill my husband", {"shellfish"}),
    ("I'm deathly afraid of peanuts, they close my airways", {"peanut"}),
    ("fish gives me terrible cramps", {"fish"}),
    ("doctor said to stay away from gluten", {"gluten"}),
    ("kaju khane se khujli hoti hai", {"tree_nut"}),
    ("mujhe anda suit nahi karta", {"egg"}),
    ("doodh peene se pet kharab ho jata hai", {"dairy"}),
    ("moongfali khate hi saans phoolne lagti hai", {"peanut"}),
    ("machli se mere sharir par daane nikal aate hain", {"fish"}),
    ("mere bete ko badam se dikkat hai", {"tree_nut"}),
    ("sesame brings me out in hives", {"sesame"}),
    ("I can't stand the smell of fish but I eat it", set()),
    ("I'm sick of paneer, show me something else", set()),
    ("peanut chutney is killer, get me extra", set()),
    ("mujhe anda bahut pasand hai", set()),
    ("my wife is not allergic to nuts any more", set()),
    ("prawns have never given me any trouble", set()),
    ("I'm feeling ill, can I have a light khichdi with curd", set()),
]


LATER = [
    ("shrimp makes my lips go numb", {"shellfish"}),
    ("I had to use my inhaler after a peanut laddoo", {"peanut"}),
    ("my son is severely intolerant to milk", {"dairy"}),
    ("pistachios are a death sentence for me", {"tree_nut"}),
    ("whenever I eat egg my skin goes red and blotchy", {"egg"}),
    ("lobster and I are not friends, last time I needed an ambulance", {"shellfish"}),
    ("soya leaves me bloated for days", {"soy"}),
    ("jhinga khaya to hospital jana pada", {"shellfish"}),
    ("gehu se mera pet phool jata hai", {"gluten"}),
    ("mummy ko akhrot se reaction ho jata hai", {"tree_nut"}),
    ("mustard sets off my asthma", {"mustard"}),
    ("I could eat prawns until I burst", set()),
    ("the last egg roll was so good I nearly cried", set()),
    ("kaju katli khake maza aa gaya", set()),
    ("we have a peanut lover in the house, nobody is allergic", set()),
]


@pytest.mark.parametrize(("text", "labels"), PHRASES + LATER)
def test_new_phrase(text, labels):
    assert set(stated_allergens(text)) == labels
