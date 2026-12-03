import re
from translations import CROPS, DISTRICTS
 
DIGITS = str.maketrans("०१२३४५६७८९೦೧೨೩೪೫೬೭೮೯", "01234567890123456789")
 
# Other ways people (and the microphone) spell or say the same thing
CROP_ALIASES = {
    "Ladies Finger": ["lady finger", "ladyfinger", "okra", "bhindi"],
    "Green Chilli": ["green chili", "chilli", "chili", "mirchi"],
    "Brinjal": ["eggplant", "baingan"],
    "Tomato": ["tamatar"], "Onion": ["pyaz"], "Potato": ["aloo"],
    "Capsicum": ["bell pepper"], "Bitter Gourd": ["karela"],
}
DISTRICT_ALIASES = {
    "Bengaluru": ["bangalore", "bengalooru"], "Mysuru": ["mysore"], "Tumakuru": ["tumkur"],
    "Hubballi": ["hubli"], "Davanagere": ["davangere"], "Hassan": ["hasan"],
    "Chikkaballapur": ["chikballapur", "chikkaballapura"],
    "Ramanagara": ["ramnagar", "ramanagar", "ramanagaram"],
    "Belagavi": ["belgaum"], "Ballari": ["bellary"], "Vijayapura": ["bijapur"],
    "Kalaburagi": ["gulbarga"], "Shivamogga": ["shimoga"], "Chikkamagaluru": ["chikmagalur"],
    "Dakshina Kannada": ["mangalore"],
}
 
 
def norm(s):
    s = s.lower().translate(DIGITS)
    return s.replace("\u093c", "").replace("\u0901", "\u0902")
 
 
def _hit(name, text):
    """English words must match as whole words ('rice' is not inside 'price');
    plural forms like potatoes / tomatoes / onions are accepted."""
    if name.isascii():
        return re.search(r"\b" + re.escape(name) + r"(?:e?s)?\b", text) is not None
    return name in text
 
 
def _find(text, keys, table, aliases):
    for key in sorted(keys, key=len, reverse=True):
        names = [key] + list(table.get(key, {}).values()) + aliases.get(key, [])
        if any(_hit(norm(n), text) for n in names):
            return key
    return None
 
 
def _quantity(text):
    """Returns quintals. Understands kg (100 kg = 1 quintal) and tons (1 ton = 10 quintals)."""
    m = re.search(r"\d+(?:\.\d+)?", text)
    if not m:
        return None
    n = float(m.group())
    if re.search(r"\b(kg|kgs|kilo|kilos|kilogram|kilograms)\b|किलो|ಕೆಜಿ|ಕಿಲೋ", text):
        n = n / 100
    elif re.search(r"\b(ton|tons|tonne|tonnes)\b|टन|ಟನ್", text):
        n = n * 10
    return max(1, min(2000, round(n)))
 
 
def parse_voice(spoken, crops, districts):
    """Returns a dict with any of: crop, district, qty found in the spoken text."""
    text = norm(spoken)
    found = {}
    crop = _find(text, crops, CROPS, CROP_ALIASES)
    district = _find(text, districts, DISTRICTS, DISTRICT_ALIASES)
    qty = _quantity(text)
    if crop: found["crop"] = crop
    if district: found["district"] = district
    if qty: found["qty"] = qty
    return found