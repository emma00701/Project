# Nominatim fixtures (U3 Step 5)

Hand-written in the shape of Nominatim `jsonv2` search results with `extratags=1`,
for tests without network access. They contain only public place data: no keys and
no personal data. The live test `tests/live/test_u3_places_live.py` checks that the
real Sagrada Família result still maps to a place of worship.
