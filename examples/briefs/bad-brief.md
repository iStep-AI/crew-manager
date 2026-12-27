# Fix the street-name cleanup

Please fix the street normalizer rule so "St." and "Street" group together.
The code is in /Users/sam/projects/shop/normalize.py, see the notes in ~/Desktop/notes.txt.

Should we drop the number from the first word or keep it? Also, option A is to
use a regex, option B is a lookup table. Your call.

Make sure it works. TBD which tests to update.
